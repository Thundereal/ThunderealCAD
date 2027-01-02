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

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <utility>

#include <BRepAdaptor_Curve.hxx>
#include <GeomAbs_Shape.hxx>
#include <Precision.hxx>
#include <TColStd_Array1OfReal.hxx>
#include <gp_Circ.hxx>
#include <gp_Vec.hxx>

#include "Curve.h"

namespace PartDesign::SheetMetal
{

namespace
{

/// How far a curve may lie from the line or the arc written for it, in mm
constexpr double same = 1e-5;
/// How far a polyline may leave its curve, in mm
constexpr double chordal = 0.01;
/// The largest arc taken for one: the files have twelve digits, of an angle
/// too, and the ends of a larger arc would no longer be the edge's
constexpr double largest = 1e4;
constexpr double turn = 2 * std::numbers::pi;

double distanceToSegment(const gp_Pnt& p, const gp_Pnt& a, const gp_Pnt& b)
{
    const gp_Vec ab(a, b), ap(a, p);
    const double l2 = ab.SquareMagnitude();
    const double t = l2 > 0 ? std::clamp(ap.Dot(ab) / l2, 0.0, 1.0) : 0.0;
    return (ap - ab * t).Magnitude();
}

/// Parameters along the curve, close enough to tell its shape: its smooth
/// pieces, each cut alike
std::vector<double> parameters(const BRepAdaptor_Curve& c, int cuts)
{
    const int n = c.NbIntervals(GeomAbs_C2);
    TColStd_Array1OfReal at(1, n + 1);
    c.Intervals(at, GeomAbs_C2);
    std::vector<double> res {at(1)};
    for (int i = 1; i <= n; ++i) {
        for (int k = 1; k <= cuts; ++k) {
            res.push_back(at(i) + (at(i + 1) - at(i)) * k / cuts);
        }
    }
    return res;
}

bool onLine(const std::vector<gp_Pnt>& pts)
{
    const gp_Pnt &a = pts.front(), &b = pts.back();
    return a.Distance(b) > Precision::Confusion()
        && std::all_of(pts.begin(), pts.end(), [&](const gp_Pnt& p) {
               return distanceToSegment(p, a, b) <= same;
           });
}

/// The points taken as an arc or a whole circle, run through one way
bool onArc(const std::vector<gp_Pnt>& pts, FlatCurve& res)
{
    const std::size_t last = pts.size() - 1;
    const bool closed = pts.front().Distance(pts.back()) <= Precision::Confusion();
    // the circle through three of them, the ends two where it is open
    const gp_Pnt &a = pts.front(), &m = pts[closed ? last / 3 : last / 2],
                 &b = closed ? pts[2 * last / 3] : pts.back();
    const gp_Vec u(a, m), v(a, b);
    const double cross = u.X() * v.Y() - u.Y() * v.X();
    if (std::abs(cross) <= Precision::SquareConfusion()) {
        return false;
    }
    const double u2 = u.SquareMagnitude(), v2 = v.SquareMagnitude();
    const gp_Pnt center(a.X() + (v.Y() * u2 - u.Y() * v2) / (2 * cross),
                        a.Y() + (u.X() * v2 - v.X() * u2) / (2 * cross),
                        a.Z());
    const double radius = center.Distance(a);
    if (radius > largest) {
        return false;
    }
    double sum = 0, before = 0;
    for (std::size_t i = 0; i <= last; ++i) {
        if (std::abs(center.Distance(pts[i]) - radius) > same) {
            return false;
        }
        const double angle = std::atan2(pts[i].Y() - center.Y(), pts[i].X() - center.X());
        if (i > 0) {
            const double step = std::remainder(angle - before, turn);
            // back along itself: no arc, though on one's circle
            if (step * cross < 0 && std::abs(step) * radius > same) {
                return false;
            }
            sum += step;
        }
        before = angle;
    }
    if (closed != (std::abs(std::abs(sum) - turn) * radius <= same)) {
        return false;
    }
    res.kind = closed ? FlatCurve::Kind::Circle : FlatCurve::Kind::Arc;
    res.center = center;
    res.radius = radius;
    res.large = std::abs(sum) > std::numbers::pi;
    if (!closed) {
        res.points = {pts.front(), pts.back()};
        if (sum < 0) {
            std::swap(res.points[0], res.points[1]);
        }
    }
    return true;
}

/// The curve from f to l, without its first point, halved until no piece
/// leaves it by more than chordal
void cut(const BRepAdaptor_Curve& c,
         double f,
         double l,
         const gp_Pnt& a,
         const gp_Pnt& b,
         int depth,
         std::vector<gp_Pnt>& points)
{
    constexpr int looks = 8;
    bool near = true;
    for (int i = 1; i < looks && near; ++i) {
        near = distanceToSegment(c.Value(f + (l - f) * i / looks), a, b) <= chordal;
    }
    if (near || depth == 0) {
        points.push_back(b);
        return;
    }
    const double mid = (f + l) / 2;
    const gp_Pnt m = c.Value(mid);
    cut(c, f, mid, a, m, depth - 1, points);
    cut(c, mid, l, m, b, depth - 1, points);
}

}  // namespace

FlatCurve flatCurve(const TopoDS_Edge& e)
{
    FlatCurve res;
    BRepAdaptor_Curve c(e);
    const double f = c.FirstParameter(), l = c.LastParameter();
    if (c.GetType() == GeomAbs_Line) {
        res.points = {c.Value(f), c.Value(l)};
        return res;
    }
    if (c.GetType() == GeomAbs_Circle) {
        const gp_Circ circle = c.Circle();
        res.center = circle.Location();
        res.radius = circle.Radius();
        if (std::abs(l - f - turn) < 1e-9) {
            res.kind = FlatCurve::Kind::Circle;
            return res;
        }
        res.kind = FlatCurve::Kind::Arc;
        res.points = {c.Value(f), c.Value(l)};
        res.large = l - f > std::numbers::pi;
        if (circle.Axis().Direction().Z() < 0) {
            std::swap(res.points[0], res.points[1]);
        }
        return res;
    }

    std::vector<gp_Pnt> pts;
    for (double t : parameters(c, 16)) {
        pts.push_back(c.Value(t));
    }
    if (onLine(pts)) {
        res.points = {pts.front(), pts.back()};
        return res;
    }
    if (onArc(pts, res)) {
        return res;
    }

    res.kind = FlatCurve::Kind::Polyline;
    // from one corner of the curve to the next
    const int n = c.NbIntervals(GeomAbs_C1);
    TColStd_Array1OfReal at(1, n + 1);
    c.Intervals(at, GeomAbs_C1);
    res.points = {c.Value(f)};
    for (int i = 1; i <= n; ++i) {
        const double mid = (at(i) + at(i + 1)) / 2;
        const gp_Pnt a = res.points.back(), m = c.Value(mid), b = c.Value(at(i + 1));
        // two at least: a closed one has no chord
        cut(c, at(i), mid, a, m, 12, res.points);
        cut(c, mid, at(i + 1), m, b, 12, res.points);
    }
    return res;
}

}  // namespace PartDesign::SheetMetal
