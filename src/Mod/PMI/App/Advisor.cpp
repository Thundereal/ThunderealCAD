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

#include "Advisor.h"
#include "GeometricTolerance.h"
#include "TolerancedFeature.h"

using namespace PMI;

namespace
{
using GT = GeometricTolerance;

enum Shape
{
    Other,
    PlaneFace,
    Width,
    Axial,
    Spherical,
    Conical,
    StraightEdge,
    CircularEdge,
    Vertex,
};

Shape shapeOf(const Primitive& p)
{
    switch (p.type) {
        case Primitive::Plane:
            return PlaneFace;
        case Primitive::Cylinder:
            return Axial;
        case Primitive::Sphere:
            return Spherical;
        case Primitive::Cone:
            return Conical;
        case Primitive::Line:
            return StraightEdge;
        case Primitive::Circle:
            return CircularEdge;
        case Primitive::Point:
            return Vertex;
        default:
            return Other;
    }
}

Shape shapeOf(const ElementReference* f)
{
    if (!f) {
        return Other;
    }
    const auto& faces = f->facePrimitives();
    if (f->getKind() == ElementReference::Axis) {
        return Axial;
    }
    if (f->getKind() == ElementReference::CentrePlane) {
        return Width;
    }
    if (faces.empty()) {
        return Other;
    }
    // A width, a pattern of them, a slot; else what stands for it: a
    // counterbored hole's hole
    double width = 0;
    if (f->isSize() && Geom::width(faces, width)) {
        return Width;
    }
    return shapeOf(f->primitive());
}

/// The faces, edges and points, each by itself
std::vector<Shape> eachOf(const ElementReference* f)
{
    std::vector<Shape> res;
    for (auto& p : f->facePrimitives()) {
        res.push_back(shapeOf(p));
    }
    return res;
}

/// What it is: one thing -- a hole, a width, an axis -- or, of several that are
/// nothing together, each: a side and a hole are not what the first of them is
std::vector<Shape> shapesOf(const ElementReference* f)
{
    if (!f || f->facePrimitives().size() < 2 || f->isSize()) {
        return {shapeOf(f)};
    }
    switch (f->getKind()) {
        case ElementReference::Axis:
        case ElementReference::CentrePlane:
        case ElementReference::CentrePoint:
        case ElementReference::Apex:
            return {shapeOf(f)};
        default:
            return eachOf(f);
    }
}

std::vector<int> characteristicsOf(Shape s)
{
    switch (s) {
        case PlaneFace:
            return {GT::Flatness, GT::Parallelism, GT::Perpendicularity, GT::Angularity,
                    GT::ProfileOfSurface, GT::Position, GT::TotalRunout, GT::CircularRunout,
                    GT::Straightness, GT::ProfileOfLine};
        case Width:
            return {GT::Position, GT::Symmetry, GT::Parallelism, GT::Perpendicularity,
                    GT::Angularity, GT::Flatness, GT::ProfileOfSurface};
        case Axial:
            return {GT::Position, GT::Perpendicularity, GT::Cylindricity, GT::Circularity,
                    GT::CircularRunout, GT::TotalRunout, GT::Coaxiality, GT::Concentricity,
                    GT::Parallelism, GT::Angularity, GT::Straightness, GT::ProfileOfSurface};
        case Spherical:
            return {GT::Position, GT::ProfileOfSurface, GT::Circularity};
        case Conical:
            return {GT::ProfileOfSurface, GT::CircularRunout, GT::Circularity, GT::Angularity,
                    GT::ProfileOfLine};
        // An edge is a line element of the part (ASME Y14.5 5.4.1, 11.5)
        case StraightEdge:
            return {GT::Straightness, GT::ProfileOfLine, GT::Parallelism, GT::Perpendicularity,
                    GT::Angularity, GT::Position};
        case CircularEdge:
            return {GT::Circularity, GT::Position, GT::ProfileOfLine, GT::CircularRunout};
        case Vertex:
            return {GT::Position};
        default:
            return {GT::ProfileOfSurface, GT::ProfileOfLine};
    }
}

std::vector<int> zoneShapesOf(Shape s, int c)
{
    std::vector<int> res {GT::NoZoneShape};
    bool axial = s == Axial || s == CircularEdge;
    if ((c == GT::Position && (axial || s == Spherical))
        || (axial && (c == GT::Coaxiality || c == GT::Concentricity || c == GT::Straightness
                      || GT::category(static_cast<GT::CharacteristicValue>(c))
                          == GT::Orientation))) {
        res.insert(res.begin(), GT::DiameterZone);
    }
    if (c == GT::Position && s == Spherical) {
        res.insert(res.begin(), GT::SphericalDiameterZone);
    }
    return res;
}

bool has(const std::vector<int>& in, int what)
{
    return std::find(in.begin(), in.end(), what) != in.end();
}

/// What \a of says of every one, in the order it says it of the first
template<typename Of>
std::vector<int> common(const std::vector<Shape>& shapes, Of of)
{
    std::vector<int> res = of(shapes.front());
    for (Shape s : shapes) {
        const std::vector<int> its = of(s);
        res.erase(std::remove_if(res.begin(), res.end(), [&](int c) { return !has(its, c); }),
                  res.end());
    }
    return res;
}

/// What it is, as a user would say it
const char* nameOf(Shape s)
{
    switch (s) {
        case PlaneFace:
            return "a flat face";
        case Width:
            return "a width";
        case Axial:
            return "a hole or a cylinder";
        case Spherical:
            return "a sphere";
        case Conical:
            return "a cone";
        case StraightEdge:
            return "a straight edge";
        case CircularEdge:
            return "a round edge";
        case Vertex:
            return "a point";
        default:
            return "such a surface";
    }
}
}  // namespace

std::vector<int> Advisor::characteristics(const ElementReference* f)
{
    return common(shapesOf(f), characteristicsOf);
}

std::vector<int> Advisor::zoneShapes(const ElementReference* f, int c)
{
    return common(shapesOf(f), [c](Shape s) { return zoneShapesOf(s, c); });
}

bool Advisor::applies(const ElementReference* f, int c, int zone, int material, std::string& why)
{
    if (!f) {
        why = "nothing to put it on";
        return false;
    }
    // Of the whole, or of each by itself: the two sides of a width are
    // straight each
    std::vector<Shape> shapes = shapesOf(f);
    if (shapes.size() == 1 && !has(characteristicsOf(shapes[0]), c)
        && f->facePrimitives().size() > 1) {
        shapes = eachOf(f);
    }
    for (Shape s : shapes) {
        if (!has(characteristicsOf(s), c)) {
            why = std::string(GT::CharacteristicEnums[c]) + " does not apply to " + nameOf(s);
            return false;
        }
        if (zone != GT::NoZoneShape && !has(zoneShapesOf(s, c), zone)) {
            why = std::string("its ")
                + (zone == GT::DiameterZone ? "diameter" : "spherical diameter")
                + " zone does not apply to " + nameOf(s);
            return false;
        }
    }
    if (material != GT::NoMaterial && !materialCondition(f, c)) {
        why = "its material condition needs a hole, a cylinder or a width";
        return false;
    }
    return true;
}

bool Advisor::materialCondition(const ElementReference* f, int c)
{
    if (!f || !f->isSize()) {
        return false;
    }
    auto cat = GT::category(static_cast<GT::CharacteristicValue>(c));
    return cat != GT::Runout && cat != GT::Profile && c != GT::Circularity
        && c != GT::Cylindricity;
}

int Advisor::datums(int c)
{
    auto cat = GT::category(static_cast<GT::CharacteristicValue>(c));
    if (cat == GT::Form) {
        return -1;
    }
    if (cat == GT::Orientation || cat == GT::Runout || c == GT::Coaxiality
        || c == GT::Concentricity || c == GT::Symmetry) {
        return 1;
    }
    return 0;
}
