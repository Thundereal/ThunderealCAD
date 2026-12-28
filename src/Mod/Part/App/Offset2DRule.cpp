// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder)                            *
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
#ifndef _PreComp_
# include <algorithm>
# include <array>
# include <cmath>
# include <BRepAdaptor_Curve.hxx>
# include <BRepBndLib.hxx>
# include <BRepGProp.hxx>
# include <BRep_Tool.hxx>
# include <Bnd_Box.hxx>
# include <GProp_GProps.hxx>
# include <ShapeAnalysis.hxx>
# include <Standard_Failure.hxx>
# include <TopExp_Explorer.hxx>
# include <TopoDS.hxx>
# include <TopoDS_Iterator.hxx>
#endif

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/ObjectIdentifier.h>
#include <Base/Console.h>
#include <Base/Exception.h>

#include "Offset2DRule.h"

FC_LOG_LEVEL_INIT("Part", true, true)

using namespace Part;

namespace
{

/// What wires are offset together in a shape
struct Together
{
    /// More than one at once
    bool several = false;
    /// The older way may end the program with them
    bool unsafe = false;
};

/// One set of wires that TopoShape::makEOffset2D() offsets at once
void addGroup(const std::vector<TopoDS_Shape>& shapes, bool openResult, Together& together)
{
    int count = 0;
    bool open = false, closed = false, curved = false, faces = false;
    auto addWire = [&](const TopoDS_Shape& wire) {
        ++count;
        (BRep_Tool::IsClosed(wire) ? closed : open) = true;
        for (TopExp_Explorer xp(wire, TopAbs_EDGE); xp.More(); xp.Next()) {
            const TopoDS_Edge& edge = TopoDS::Edge(xp.Current());
            if (BRep_Tool::Degenerated(edge)) {
                continue;
            }
            const auto type = BRepAdaptor_Curve(edge).GetType();
            curved = curved || (type != GeomAbs_Line && type != GeomAbs_Circle);
        }
    };
    for (const auto& shape : shapes) {
        if (shape.ShapeType() == TopAbs_FACE) {
            faces = true;
            for (TopExp_Explorer xp(shape, TopAbs_WIRE); xp.More(); xp.Next()) {
                addWire(xp.Current());
            }
        }
        else if (shape.ShapeType() == TopAbs_WIRE || shape.ShapeType() == TopAbs_EDGE) {
            addWire(shape);
        }
    }
    if (count > 1) {
        together.several = true;
        together.unsafe = together.unsafe || curved || (openResult && !faces && open && closed);
    }
}

/// As TopoShape::makEOffset2D() takes a shape apart
void addShape(const TopoDS_Shape& shape, bool openResult, bool intersection, Together& together)
{
    if (shape.ShapeType() != TopAbs_COMPOUND) {
        addGroup({shape}, openResult, together);
        return;
    }
    std::vector<TopoDS_Shape> group;
    for (TopoDS_Iterator it(shape); it.More(); it.Next()) {
        if (intersection && it.Value().ShapeType() != TopAbs_COMPOUND) {
            group.push_back(it.Value());
        }
        else {
            addShape(it.Value(), openResult, intersection, together);
        }
    }
    addGroup(group, openResult, together);
}

/// Each wire's place, extent, length and area, in an order of their own
std::vector<std::array<double, 8>> sizesOf(const TopoShape& shape)
{
    std::vector<std::array<double, 8>> sizes;
    for (const auto& wire : shape.getSubShapes(TopAbs_WIRE)) {
        Bnd_Box box;
        BRepBndLib::AddOptimal(wire, box, Standard_False, Standard_False);
        std::array<double, 8> size {};
        if (!box.IsVoid()) {
            box.Get(size[0], size[1], size[2], size[3], size[4], size[5]);
        }
        GProp_GProps length;
        BRepGProp::LinearProperties(wire, length);
        size[6] = length.Mass();
        size[7] = std::abs(ShapeAnalysis::ContourArea(TopoDS::Wire(wire)));
        sizes.push_back(size);
    }
    return sizes;
}

/// Whether the same wires are in both, whatever their order
bool sameSizes(const TopoShape& one, const TopoShape& other, double offset)
{
    const auto a = sizesOf(one);
    auto b = sizesOf(other);
    if (a.size() != b.size()
        || one.countSubShapes(TopAbs_FACE) != other.countSubShapes(TopAbs_FACE)) {
        return false;
    }
    const double slack = 1e-3 * std::abs(offset);
    for (const auto& size : a) {
        const auto same = std::find_if(b.begin(), b.end(), [&](const auto& is) {
            for (int i = 0; i < 7; ++i) {
                if (std::abs(is[i] - size[i]) > (i < 6 ? slack : 10.0 * slack)) {
                    return false;
                }
            }
            return std::abs(is[7] - size[7]) <= slack * size[6];
        });
        if (same == b.end()) {
            return false;
        }
        b.erase(same);
    }
    return true;
}

/// Whether the edges are the same ones in the same order, by the same names
bool sameElements(const TopoShape& one, const TopoShape& other, double offset)
{
    const auto a = one.getSubShapes(TopAbs_EDGE);
    const auto b = other.getSubShapes(TopAbs_EDGE);
    if (a.size() != b.size()) {
        return false;
    }
    for (size_t i = 0; i < a.size(); ++i) {
        GProp_GProps is, was;
        BRepGProp::LinearProperties(a[i], was);
        BRepGProp::LinearProperties(b[i], is);
        if (was.CentreOfMass().Distance(is.CentreOfMass()) > 1e-3 * std::abs(offset)) {
            return false;
        }
    }
    const auto was = one.getElementMap();
    const auto is = other.getElementMap();
    return was.size() == is.size()
        && std::equal(was.begin(), was.end(), is.begin(), [](const auto& x, const auto& y) {
               return x.index == y.index && x.name == y.name;
           });
}

}  // namespace

Offset2DRule::Offset2DRule(const App::DocumentObject& object, App::PropertyInteger& rule)
    : object(object)
    , rule(rule)
{}

TopoShape Offset2DRule::make(const TopoShape& source,
                             const App::StringHasherRef& hasher,
                             double offset,
                             TopoShape::JoinType join,
                             bool fill,
                             bool openResult,
                             bool intersection)
{
    auto run = [&](TopoShape::EachWire* wires) {
        return TopoShape(0, hasher)
            .makEOffset2D(source, offset, join, fill, openResult, intersection, nullptr, wires);
    };
    if (rule.getValue() >= Each) {
        return run(&each);
    }
    Together together;
    addShape(source.getShape(), openResult, intersection, together);
    if (!together.several) {
        return run(&each);
    }
    if (together.unsafe) {
        unsafe = true;
        return run(&each);
    }
    if (rule.getValue() <= Older) {
        older = true;
        return run(nullptr);
    }

    TopoShape before;
    try {
        before = run(nullptr);
    }
    catch (Base::Exception&) {
    }
    catch (Standard_Failure&) {
    }
    if (before.isNull()) {
        // nothing was made of it before
        settled = true;
        return run(&each);
    }
    TopoShape::EachWire wires;
    TopoShape shape;
    try {
        shape = run(&wires);
    }
    catch (Base::Exception&) {
        older = true;
        return before;
    }
    catch (Standard_Failure&) {
        older = true;
        return before;
    }
    settled = true;
    if (!sameSizes(before, shape, offset)) {
        differs = true;
        return before;
    }
    if (!sameElements(before, shape, offset)) {
        reordered = true;
        return before;
    }
    each.swallowed += wires.swallowed;
    return shape;
}

void Offset2DRule::finish()
{
    const long was = rule.getValue();
    long is = was;
    if (was == Unset && differs) {
        is = Older;
    }
    else if (was == Unset && reordered) {
        // as it was, and looked at again the next time
    }
    else if (was < Each && !older) {
        // Nothing of it is made the older way. By the new one from now on, or,
        // where there is but one outline to offset, by neither: looked at
        // again when there are more.
        is = settled || unsafe ? Each : Unset;
    }
    if (is != was) {
        rule.setValue(is);
    }
    if (unsafe && (was == Unset || is != was)) {
        FC_WARN(object.getFullName()
                << ": made anew by the present rule, each outline by itself: the older one may end "
                   "the program with outlines such as these. Compare the result.");
    }
    if (const char* text = note(rule)) {
        FC_WARN(object.getFullName() << ": " << text);
    }
    if (each.swallowed == 1) {
        FC_WARN(object.getFullName() << ": nothing is left of one outline or hole by this offset.");
    }
    else if (each.swallowed) {
        FC_WARN(object.getFullName() << ": nothing is left of " << each.swallowed
                                     << " outlines or holes by this offset.");
    }
}

void Offset2DRule::settingSet(App::DocumentObject& object,
                              const App::Property& setting,
                              App::PropertyInteger& rule)
{
    const auto doc = object.getDocument();
    if (rule.getValue() >= Each || !doc || object.isRestoring() || doc->isPerformingTransaction()
        || doc->testStatus(App::Document::Importing) || doc->testStatus(App::Document::Recomputing)
        || object.isRecomputing()
        || object.getExpression(App::ObjectIdentifier(setting)).expression) {
        return;
    }
    rule.setValue(Each);
    // set to the value it has, nothing else would have it made
    object.touch();
}

const char* Offset2DRule::note(const App::PropertyInteger& rule)
{
    return rule.getValue() <= Older
        ? QT_TRANSLATE_NOOP("Part::Offset2D",
                            "Made by an older rule: some outlines grew and others shrank. Change "
                            "an offset setting to have it made anew.")
        : nullptr;
}
