// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cmath>
#include <unordered_map>

#include <Mod/Part/App/Geometry.h>

#include "Constraint.h"
#include "ExternalGeometryExtension.h"
#include "GeoEnum.h"
#include "SketchDiff.h"
#include "SketchGeometryExtension.h"

using namespace Sketcher;

namespace
{

/// Two places a solver left one point are one place: two solves of one
/// sketch end 1e-14 apart, and nothing a hand moved is this near where it
/// was (the same bound as a merge's, SketchMerge.cpp)
constexpr double SamePlace = 1e-7;
constexpr double SameAngle = 1e-9;

const SketchGeometryExtension* sketchExt(const Part::Geometry* geo)
{
    if (!geo) {
        return nullptr;
    }
    return static_cast<const SketchGeometryExtension*>(
        geo->getExtensionPtr(SketchGeometryExtension::getClassTypeId()));
}

const ExternalGeometryExtension* externalExt(const Part::Geometry* geo)
{
    if (!geo) {
        return nullptr;
    }
    return static_cast<const ExternalGeometryExtension*>(
        geo->getExtensionPtr(ExternalGeometryExtension::getClassTypeId()));
}

long idOf(const Part::Geometry* geo)
{
    const auto ext = sketchExt(geo);
    return ext ? ext->getId() : 0;
}

/// The ids of a list, or, where one has none or one is held twice, the
/// places in it counted from one: matched by order
std::vector<long> idsOf(const std::vector<const Part::Geometry*>& list, bool& byOrder)
{
    std::vector<long> ids;
    ids.reserve(list.size());
    std::unordered_map<long, int> seen;
    seen.reserve(list.size());
    for (auto geo : list) {
        const long id = idOf(geo);
        if (id == 0 || !seen.emplace(id, 1).second) {
            byOrder = true;
        }
        ids.push_back(id);
    }
    return ids;
}

void ordered(std::vector<long>& ids, std::size_t size)
{
    ids.resize(size);
    for (std::size_t i = 0; i < size; ++i) {
        ids[i] = static_cast<long>(i) + 1;
    }
}

/// What differs between two geometries of one id
std::vector<std::string> geometryChange(const Part::Geometry* a, const Part::Geometry* b,
                                        bool external)
{
    std::vector<std::string> what;
    if (!a || !b) {
        return what;
    }
    if (a->getTypeId() != b->getTypeId()) {
        what.emplace_back("type");
    }
    else {
        bool same = false;
        try {
            same = a->isSame(*b, SamePlace, SameAngle);
        }
        catch (...) {
            same = false;
        }
        if (!same) {
            what.emplace_back("shape");
        }
    }
    const auto ea = sketchExt(a);
    const auto eb = sketchExt(b);
    if (ea && eb) {
        if (ea->testGeometryMode(GeometryMode::Construction)
            != eb->testGeometryMode(GeometryMode::Construction)) {
            what.emplace_back("construction");
        }
        if (ea->testGeometryMode(GeometryMode::Blocked)
            != eb->testGeometryMode(GeometryMode::Blocked)) {
            what.emplace_back("blocked");
        }
        if (ea->getInternalType() != eb->getInternalType()) {
            what.emplace_back("role");
        }
    }
    if (external) {
        const auto xa = externalExt(a);
        const auto xb = externalExt(b);
        if (xa && xb && (xa->getRef() != xb->getRef() || xa->getFlags() != xb->getFlags())) {
            what.emplace_back("source");
        }
    }
    return what;
}

/// Each of two lists of geometry matched by id: the same, changed, gone
/// from `a`, new in `b`
std::vector<SketchDiff::Item> matchGeometry(const std::vector<const Part::Geometry*>& a,
                                            const std::vector<const Part::Geometry*>& b,
                                            const std::vector<long>& idsA,
                                            const std::vector<long>& idsB, bool external)
{
    std::vector<SketchDiff::Item> items;
    items.reserve(std::max(a.size(), b.size()));
    std::unordered_map<long, int> inB;
    inB.reserve(b.size());
    for (int j = 0; j < static_cast<int>(b.size()); ++j) {
        inB.emplace(idsB[j], j);
    }
    std::vector<bool> matched(b.size(), false);
    for (int i = 0; i < static_cast<int>(a.size()); ++i) {
        SketchDiff::Item item;
        item.id = idsA[i];
        item.before = i;
        auto it = inB.find(idsA[i]);
        if (it == inB.end() || matched[it->second]) {
            item.change = SketchDiff::Change::Removed;
        }
        else {
            item.after = it->second;
            matched[it->second] = true;
            item.what = geometryChange(a[i], b[it->second], external);
            item.change = item.what.empty() ? SketchDiff::Change::Same : SketchDiff::Change::Changed;
        }
        items.push_back(std::move(item));
    }
    for (int j = 0; j < static_cast<int>(b.size()); ++j) {
        if (!matched[j]) {
            SketchDiff::Item item;
            item.change = SketchDiff::Change::Added;
            item.id = idsB[j];
            item.after = j;
            items.push_back(std::move(item));
        }
    }
    return items;
}

/// What a constraint refers to, said by the ids of the geometry it names:
/// `g4.1` the start of the geometry of id 4, `e7.0` the external one of id
/// 7, `x-1.0` an axis
std::string references(const Constraint& c, const SketchDiff::State& s,
                       const std::vector<long>& geoIds, const std::vector<long>& extIds)
{
    std::string out;
    for (std::size_t e = 0; e < c.getElementsSize(); ++e) {
        const int at = c.getGeoId(e);
        out += ',';
        if (at == GeoEnum::GeoUndef) {
            continue;
        }
        if (at >= 0 && at < static_cast<int>(s.geometry.size())) {
            out += "g" + std::to_string(geoIds[at]);
        }
        else if (at <= GeoEnum::RefExt && -at - 1 < static_cast<int>(s.external.size())) {
            out += "e" + std::to_string(extIds[-at - 1]);
        }
        else {
            // an axis, or a place no list has
            out += "x" + std::to_string(at);
        }
        out += "." + std::to_string(c.getPosIdAsInt(e));
    }
    return out;
}

std::vector<std::string> constraintChange(const Constraint& a, const Constraint& b,
                                          const std::string& refsA, const std::string& refsB)
{
    std::vector<std::string> what;
    if (a.Type != b.Type || a.AlignmentType != b.AlignmentType
        || a.InternalAlignmentIndex != b.InternalAlignmentIndex) {
        what.emplace_back("type");
    }
    // A reference dimension measures: its value follows the geometry, and
    // the geometry says that change
    if (a.isDriving && b.isDriving
        && std::fabs(a.getValue() - b.getValue())
            > SamePlace * std::max(1.0, std::fabs(a.getValue()))) {
        what.emplace_back("value");
    }
    if (a.Name != b.Name) {
        what.emplace_back("name");
    }
    if (a.isDriving != b.isDriving) {
        what.emplace_back("driving");
    }
    if (a.isActive != b.isActive) {
        what.emplace_back("active");
    }
    if (refsA != refsB) {
        what.emplace_back("references");
    }
    return what;
}

}  // namespace

int SketchDiff::Result::count(const std::vector<Item>& items, Change change)
{
    int n = 0;
    for (const auto& item : items) {
        n += item.change == change ? 1 : 0;
    }
    return n;
}

bool SketchDiff::Result::same() const
{
    for (const auto* list : {&geometry, &external, &constraints}) {
        for (const auto& item : *list) {
            if (item.change != Change::Same) {
                return false;
            }
        }
    }
    return true;
}

const char* SketchDiff::name(Change change)
{
    switch (change) {
        case Change::Added:
            return "added";
        case Change::Removed:
            return "removed";
        case Change::Changed:
            return "changed";
        case Change::Same:
        default:
            return "same";
    }
}

SketchDiff::Result SketchDiff::compare(const State& a, const State& b)
{
    Result result;

    // Geometry by its id; a list where an id is missing or held twice, by
    // its order, both lists alike
    bool geoByOrder = false;
    std::vector<long> geoA = idsOf(a.geometry, geoByOrder);
    std::vector<long> geoB = idsOf(b.geometry, geoByOrder);
    if (geoByOrder) {
        ordered(geoA, a.geometry.size());
        ordered(geoB, b.geometry.size());
    }
    result.geometryByOrder = geoByOrder;
    result.geometry = matchGeometry(a.geometry, b.geometry, geoA, geoB, false);

    // The axes are nobody's to number: their ids are below one. Each list's
    // other external geometry by its id, or by its order as above.
    bool extByOrder = false;
    std::vector<long> extA = idsOf(a.external, extByOrder);
    std::vector<long> extB = idsOf(b.external, extByOrder);
    if (extByOrder) {
        ordered(extA, a.external.size());
        ordered(extB, b.external.size());
    }
    {
        // The two axes are the same in every sketch: not listed
        auto user = [](const std::vector<const Part::Geometry*>& list,
                       const std::vector<long>& ids, std::vector<const Part::Geometry*>& geos,
                       std::vector<long>& kept, std::vector<int>& at) {
            for (int i = 0; i < static_cast<int>(list.size()); ++i) {
                if (-i - 1 > GeoEnum::RefExt) {
                    continue;   // GeoId -1 and -2: the axes
                }
                geos.push_back(list[i]);
                kept.push_back(ids[i]);
                at.push_back(i);
            }
        };
        std::vector<const Part::Geometry*> ua, ub;
        std::vector<long> ia, ib;
        std::vector<int> pa, pb;
        user(a.external, extA, ua, ia, pa);
        user(b.external, extB, ub, ib, pb);
        result.external = matchGeometry(ua, ub, ia, ib, true);
        // Places as in ExternalGeo, axes included
        for (auto& item : result.external) {
            item.before = item.before >= 0 ? pa[item.before] : -1;
            item.after = item.after >= 0 ? pb[item.after] : -1;
        }
    }

    // Constraints by their ids. A state saved before constraints had them
    // reads 0 for each: numbered in list order, as the sketch numbers them
    // when it reads such a file.
    auto conIds = [&](const std::vector<const Constraint*>& list) {
        std::vector<long> ids;
        ids.reserve(list.size());
        bool none = !list.empty();
        for (auto c : list) {
            ids.push_back(c ? c->Id : 0);
            none = none && ids.back() == 0;
        }
        if (none) {
            result.constraintsByOrder = true;
            ordered(ids, list.size());
        }
        return ids;
    };
    std::vector<long> conA = conIds(a.constraints);
    std::vector<long> conB = conIds(b.constraints);
    std::unordered_map<long, int> inB;
    inB.reserve(b.constraints.size());
    for (int j = 0; j < static_cast<int>(b.constraints.size()); ++j) {
        inB.emplace(conB[j], j);
    }
    std::vector<bool> matched(b.constraints.size(), false);
    for (int i = 0; i < static_cast<int>(a.constraints.size()); ++i) {
        Item item;
        item.id = conA[i];
        item.before = i;
        auto it = inB.find(conA[i]);
        if (!a.constraints[i] || it == inB.end() || matched[it->second]
            || !b.constraints[it->second]) {
            item.change = Change::Removed;
        }
        else {
            const int j = it->second;
            item.after = j;
            matched[j] = true;
            item.what = constraintChange(*a.constraints[i], *b.constraints[j],
                                         references(*a.constraints[i], a, geoA, extA),
                                         references(*b.constraints[j], b, geoB, extB));
            item.change = item.what.empty() ? Change::Same : Change::Changed;
        }
        result.constraints.push_back(std::move(item));
    }
    for (int j = 0; j < static_cast<int>(b.constraints.size()); ++j) {
        if (!matched[j]) {
            Item item;
            item.change = Change::Added;
            item.id = conB[j];
            item.after = j;
            result.constraints.push_back(std::move(item));
        }
    }
    return result;
}
