// SPDX-License-Identifier: LGPL-2.1-or-later

// A centre line's dashes are laid out from its middle (register 946): a pen's
// pattern begins at the line's end and stops where the line does, so that the
// centre line of a 9 mm hole crossed its circle on one side only. Read back
// here from the pen, as a painter walks it.

#include "gtest/gtest.h"

#include <cmath>
#include <vector>

#include <QPen>

#include <Mod/TechDraw/App/LineGenerator.h>

using TechDraw::LineGenerator;

namespace
{

constexpr double Width = 0.25;
constexpr double Pi = 3.14159265358979323846;

// ASME's Center: LongDash, Space, Dash, Space, in pen widths
QPen centrePen(const QVector<qreal>& pattern = {24, 12, 12, 12})
{
    QPen pen;
    pen.setWidthF(Width);
    pen.setStyle(Qt::CustomDashLine);
    pen.setDashPattern(pattern);
    return pen;
}

struct Mark
{
    double from;
    double to;
    double middle() const { return 0.5 * (from + to); }
    double size() const { return to - from; }
};

// the marks along a line of `length` mm, in mm from its start, cut at its ends
std::vector<Mark> marksOf(const QPen& pen, double length)
{
    if (pen.style() == Qt::SolidLine) {
        return {{0.0, length}};
    }
    const QVector<qreal> pattern = pen.dashPattern();
    double period = 0.0;
    for (const qreal part : pattern) {
        period += part;
    }
    std::vector<Mark> marks;
    double at = -std::fmod(pen.dashOffset(), period);
    const double whole = length / pen.widthF();
    while (at < whole) {
        for (int i = 0; i < pattern.size(); ++i) {
            const double from = std::max(at, 0.0);
            const double to = std::min(at + pattern[i], whole);
            if (i % 2 == 0 && to - from > 1e-6) {
                marks.push_back({from * Width, to * Width});
            }
            at += pattern[i];
        }
    }
    return marks;
}

const Mark* markAt(const std::vector<Mark>& marks, double place)
{
    for (const Mark& mark : marks) {
        if (mark.from - 1e-6 <= place && place <= mark.to + 1e-6) {
            return &mark;
        }
    }
    return nullptr;
}

}  // namespace

TEST(CentreLineLayout, aLineHasALongMarkAtBothEndsAndInItsMiddle)
{
    for (const double length : {18.5, 24.0, 38.0, 51.0, 75.0, 200.0, 999.0}) {
        QPen pen = centrePen();
        LineGenerator::layCentreLine(pen, length);
        const auto marks = marksOf(pen, length);
        ASSERT_GE(marks.size(), 5U) << length;
        const double size = marks.front().size();
        EXPECT_NEAR(marks.front().from, 0.0, 1e-6) << length;
        EXPECT_NEAR(marks.back().to, length, 1e-4) << length;
        EXPECT_NEAR(marks.back().size(), size, 1e-4) << length;
        const Mark* middle = markAt(marks, 0.5 * length);
        ASSERT_NE(middle, nullptr) << length;
        EXPECT_NEAR(middle->middle(), 0.5 * length, 1e-4) << length;
        EXPECT_NEAR(middle->size(), size, 1e-4) << length;
        // long is long: the shorter mark beside it is half its length, as in the
        // standard, and the whole within half and one and a half times its own
        EXPECT_NEAR(marks[1].size(), 0.5 * size, 1e-4) << length;
        EXPECT_GE(size, 0.5 * 24 * Width - 1e-6) << length;
        EXPECT_LE(size, 1.5 * 24 * Width) << length;
    }
}

TEST(CentreLineLayout, aSmallHolesCrossIsPlain)
{
    // the 9 mm hole of the manual's part, its lines 2 mm past it
    QPen pen = centrePen();
    LineGenerator::layCentreLine(pen, 13.0);
    EXPECT_EQ(pen.style(), Qt::SolidLine);
}

TEST(CentreLineLayout, theLimitIsTheSameInEveryWidth)
{
    // the 20 mm bore's cross has its pattern in the width new lines have, 0.35 mm;
    // it was plain there with the limit counted in the line's width
    for (const double width : {0.13, 0.18, 0.25, 0.35, 0.5}) {
        for (const double length : {9.0, 13.0, 17.0, 19.0, 24.0, 30.0, 37.0, 61.0}) {
            QPen pen = centrePen();
            pen.setWidthF(width);
            LineGenerator::layCentreLine(pen, length);
            EXPECT_EQ(pen.style(), length < 18.0 ? Qt::SolidLine : Qt::CustomDashLine)
                << width << " mm wide, " << length << " mm long";
        }
    }
    // ISO's gap is three widths: squeezed, the marks' round ends would close it
    QPen iso = centrePen({24, 3, 1, 3});
    LineGenerator::layCentreLine(iso, 0.4 * 86 * Width);
    EXPECT_EQ(iso.style(), Qt::SolidLine);
}

TEST(CentreLineLayout, aDashedLineKeepsItsPattern)
{
    for (const QVector<qreal>& pattern :
         {QVector<qreal> {12, 3}, QVector<qreal> {1, 3}, QVector<qreal> {12, 12, 12, 12}}) {
        QPen pen = centrePen(pattern);
        pen.setDashOffset(3.0);
        LineGenerator::layCentreLine(pen, 13.0);
        EXPECT_EQ(pen.dashPattern(), pattern);
        EXPECT_DOUBLE_EQ(pen.dashOffset(), 3.0);
    }
    QPen solid(Qt::SolidLine);
    LineGenerator::layCentreLine(solid, 50.0);
    EXPECT_EQ(solid.style(), Qt::SolidLine);
}

TEST(CentreLineLayout, aBoltCircleHasALongMarkThroughEachHole)
{
    const double length = 2.0 * Pi * 42.05;
    // the four holes of the manual's plate, unevenly spaced; six evenly; two about
    // one point; one; across the line's start
    const std::vector<std::vector<double>> holes = {
        {18.6, 113.4, 150.7, 245.6},
        {0.0, length / 6, length / 3, length / 2, length * 2 / 3, length * 5 / 6},
        {40.0, 40.0, 170.0},
        {100.0},
        {-3.0, 1.5 * length + 10.0},
    };
    for (const auto& at : holes) {
        QPen pen = centrePen();
        LineGenerator::layCentreLine(pen, length, true, at);
        ASSERT_EQ(pen.style(), Qt::CustomDashLine);
        EXPECT_EQ(pen.dashPattern().size() % 2, 0);
        EXPECT_LE(pen.dashPattern().size(), 255);
        // twice round, so that a mark over the start is whole
        const auto marks = marksOf(pen, 2.0 * length);
        for (const double hole : at) {
            const double place = std::fmod(std::fmod(hole, length) + length, length) + 0.0;
            const double seen = place < 10.0 ? place + length : place;
            const Mark* mark = markAt(marks, seen);
            ASSERT_NE(mark, nullptr) << hole;
            EXPECT_GE(mark->size(), 0.5 * 24 * Width - 1e-3) << hole;
            EXPECT_GE(seen - mark->from, 0.25 * 24 * Width - 1e-3) << hole;
            EXPECT_GE(mark->to - seen, 0.25 * 24 * Width - 1e-3) << hole;
        }
    }
}

TEST(CentreLineLayout, aVeryLongCircleIsEvenAllRound)
{
    const double length = 2.0 * Pi * 2000.0;
    QPen pen = centrePen();
    LineGenerator::layCentreLine(pen, length, true, {100.0});
    EXPECT_EQ(pen.dashPattern().size(), 4);
    double period = 0.0;
    for (const qreal part : pen.dashPattern()) {
        period += part;
    }
    const double count = length / Width / period;
    EXPECT_NEAR(count, std::round(count), 1e-6);
    const auto marks = marksOf(pen, length);
    const Mark* mark = markAt(marks, 100.0);
    ASSERT_NE(mark, nullptr);
    EXPECT_NEAR(mark->middle(), 100.0, 1e-3);
}
