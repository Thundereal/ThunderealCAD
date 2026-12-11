// SPDX-License-Identifier: LGPL-2.1-or-later

// Two states of a sketch compared thing by thing (docs/ConstraintIds.md,
// "Comparing two states"): geometry by its id, constraints by theirs, and
// what a constraint refers to by the ids of the geometry it names.

#include <gtest/gtest.h>

#include <algorithm>
#include <chrono>
#include <iostream>
#include <memory>
#include <regex>
#include <string>
#include <vector>

#include <FCConfig.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/TransactionValue.h>
#include <Mod/Part/App/Geometry.h>
#include <Mod/Sketcher/App/Constraint.h>
#include <Mod/Sketcher/App/GeoEnum.h>
#include <Mod/Sketcher/App/GeometryFacade.h>
#include <Mod/Sketcher/App/PropertyConstraintList.h>
#include <Mod/Sketcher/App/SketchDiff.h>
#include <Mod/Sketcher/App/SketchObject.h>
#include <src/App/InitApplication.h>

namespace
{

using Sketcher::Constraint;
using Sketcher::GeoElementId;
using Sketcher::PointPos;
using Sketcher::SketchDiff;
using Sketcher::SketchObject;
using Change = Sketcher::SketchDiff::Change;

/// A sketch's lists as they are now, its own copies: one state
struct Snapshot
{
    std::vector<std::unique_ptr<Part::Geometry>> geo;
    std::vector<std::unique_ptr<Part::Geometry>> ext;
    std::vector<std::unique_ptr<Constraint>> cons;

    explicit Snapshot(const SketchObject* sketch)
    {
        for (auto g : sketch->Geometry.getValues()) {
            geo.emplace_back(g->clone());
        }
        for (auto g : sketch->ExternalGeo.getValues()) {
            ext.emplace_back(g->clone());
        }
        for (auto c : sketch->Constraints.getValues()) {
            cons.emplace_back(c->clone());
        }
    }

    SketchDiff::State state() const
    {
        SketchDiff::State s;
        for (auto& g : geo) {
            s.geometry.push_back(g.get());
        }
        for (auto& g : ext) {
            s.external.push_back(g.get());
        }
        for (auto& c : cons) {
            s.constraints.push_back(c.get());
        }
        return s;
    }
};

int count(const std::vector<SketchDiff::Item>& items, Change change)
{
    return SketchDiff::Result::count(items, change);
}

bool says(const SketchDiff::Item& item, const char* what)
{
    return std::find(item.what.begin(), item.what.end(), what) != item.what.end();
}

class SketchDiffTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _docName = App::GetApplication().getUniqueDocumentName("sdiff");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _sketch = static_cast<SketchObject*>(_doc->addObject("Sketcher::SketchObject", "Sketch"));
    }

    void TearDown() override
    {
        if (App::GetApplication().getDocument(_docName.c_str())) {
            App::GetApplication().closeDocument(_docName.c_str());
        }
    }

    /// A line from (x, 0) to (x + 10, 5), its GeoId
    static int addLine(SketchObject* sketch, double x)
    {
        Part::GeomLineSegment line;
        line.setPoints(Base::Vector3d(x, 0, 0), Base::Vector3d(x + 10, 5, 0));
        return sketch->addGeometry(&line);
    }

    static std::unique_ptr<Constraint> horizontal(int geoId)
    {
        auto c = std::make_unique<Constraint>();
        c->Type = Sketcher::Horizontal;
        c->setElement(0, GeoElementId(geoId, PointPos::none));
        return c;
    }

    static std::unique_ptr<Constraint> distance(int geoId, double value)
    {
        auto c = std::make_unique<Constraint>();
        c->Type = Sketcher::Distance;
        c->setElement(0, GeoElementId(geoId, PointPos::none));
        c->setValue(value);
        return c;
    }

    /// `n` lines, a horizontal on each: n geometries, n constraints
    void fill(SketchObject* sketch, int n)
    {
        std::vector<Part::Geometry*> lines;
        std::vector<std::unique_ptr<Part::GeomLineSegment>> owned;
        for (int i = 0; i < n; ++i) {
            owned.push_back(std::make_unique<Part::GeomLineSegment>());
            owned.back()->setPoints(Base::Vector3d(20.0 * i, 0, 0),
                                    Base::Vector3d(20.0 * i + 10, 0, 0));
            lines.push_back(owned.back().get());
        }
        sketch->addGeometry(lines);
        std::vector<std::unique_ptr<Constraint>> made;
        std::vector<Constraint*> cons;
        for (int i = 0; i < n; ++i) {
            made.push_back(horizontal(i));
            cons.push_back(made.back().get());
        }
        sketch->addConstraints(cons);
    }

    std::string _docName;
    App::Document* _doc {};
    SketchObject* _sketch {};
};

TEST_F(SketchDiffTest, identicalStatesAreAllSame)
{
    fill(_sketch, 3);
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.geometry, Change::Same), 3);
    EXPECT_EQ(count(r.constraints, Change::Same), 3);
    EXPECT_TRUE(r.same());
    EXPECT_FALSE(r.constraintsByOrder);
    EXPECT_FALSE(r.geometryByOrder);
}

TEST_F(SketchDiffTest, aMovedLineIsChangedNotRemovedAndAdded)
{
    fill(_sketch, 3);
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    static_cast<Part::GeomLineSegment*>(b.geo[1].get())
        ->setPoints(Base::Vector3d(25, 3, 0), Base::Vector3d(40, 3, 0));
    auto r = SketchDiff::compare(a.state(), b.state());
    ASSERT_EQ(r.geometry.size(), 3u);
    EXPECT_EQ(count(r.geometry, Change::Changed), 1);
    EXPECT_EQ(count(r.geometry, Change::Removed), 0);
    EXPECT_EQ(count(r.geometry, Change::Added), 0);
    EXPECT_EQ(r.geometry[1].change, Change::Changed);
    EXPECT_TRUE(says(r.geometry[1], "shape"));
    EXPECT_EQ(r.geometry[1].before, 1);
    EXPECT_EQ(r.geometry[1].after, 1);
    EXPECT_EQ(r.geometry[1].id, Sketcher::GeometryFacade::getId(a.geo[1].get()));
    EXPECT_EQ(count(r.constraints, Change::Same), 3);
}

TEST_F(SketchDiffTest, deletingConstraintTwoOfFiveIsOneRemovedAndNoneChanged)
{
    fill(_sketch, 5);
    Snapshot a(_sketch);
    ASSERT_EQ(_sketch->delConstraint(1), 0);
    Snapshot b(_sketch);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.constraints, Change::Removed), 1);
    EXPECT_EQ(count(r.constraints, Change::Changed), 0);
    EXPECT_EQ(count(r.constraints, Change::Added), 0);
    EXPECT_EQ(count(r.constraints, Change::Same), 4);
    for (const auto& item : r.constraints) {
        if (item.change == Change::Removed) {
            EXPECT_EQ(item.before, 1);
            EXPECT_EQ(item.id, a.cons[1]->Id);
        }
    }
}

TEST_F(SketchDiffTest, deletingGeometryRenumbersGeoIdsAndChangesNoConstraint)
{
    fill(_sketch, 4);
    Snapshot a(_sketch);
    ASSERT_EQ(_sketch->delGeometry(0), 0);
    Snapshot b(_sketch);
    // the horizontal of line 2 named GeoId 2 and names GeoId 1 now
    ASSERT_EQ(b.cons.size(), 3u);
    ASSERT_EQ(b.cons[1]->getGeoId(0), 1);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.geometry, Change::Removed), 1);
    EXPECT_EQ(count(r.geometry, Change::Same), 3);
    // the constraint on the line deleted goes with it; the rest are as they were
    EXPECT_EQ(count(r.constraints, Change::Removed), 1);
    EXPECT_EQ(count(r.constraints, Change::Changed), 0);
    EXPECT_EQ(count(r.constraints, Change::Same), 3);
}

TEST_F(SketchDiffTest, aConstraintMovedToAnotherLineChangesItsReferences)
{
    fill(_sketch, 3);
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    b.cons[0]->setGeoId(0, 2);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.constraints, Change::Changed), 1);
    EXPECT_TRUE(says(r.constraints[0], "references"));
}

TEST_F(SketchDiffTest, aDatumValueChangeIsChanged)
{
    int line = addLine(_sketch, 0);
    _sketch->addConstraint(distance(line, 10));
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    b.cons[0]->setValue(12);
    auto r = SketchDiff::compare(a.state(), b.state());
    ASSERT_EQ(r.constraints.size(), 1u);
    EXPECT_EQ(r.constraints[0].change, Change::Changed);
    EXPECT_TRUE(says(r.constraints[0], "value"));
}

TEST_F(SketchDiffTest, aReferenceDimensionFollowsItsGeometryAndIsNotChangedByIt)
{
    int line = addLine(_sketch, 0);
    auto c = distance(line, 10);
    c->isDriving = false;
    _sketch->addConstraint(std::move(c));
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    b.cons[0]->setValue(14);
    auto r = SketchDiff::compare(a.state(), b.state());
    ASSERT_EQ(r.constraints.size(), 1u);
    EXPECT_EQ(r.constraints[0].change, Change::Same);
}

TEST_F(SketchDiffTest, renamingAndDrivingAndActiveAreChanges)
{
    fill(_sketch, 3);
    _sketch->addConstraint(distance(0, 10));
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    b.cons[0]->Name = "Level";
    b.cons[1]->isActive = false;
    b.cons[3]->isDriving = false;
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.constraints, Change::Changed), 3);
    EXPECT_TRUE(says(r.constraints[0], "name"));
    EXPECT_TRUE(says(r.constraints[1], "active"));
    EXPECT_TRUE(says(r.constraints[3], "driving"));
}

TEST_F(SketchDiffTest, togglingConstructionIsChanged)
{
    fill(_sketch, 2);
    Snapshot a(_sketch);
    Snapshot b(_sketch);
    Sketcher::GeometryFacade::setConstruction(b.geo[0].get(), true);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.geometry, Change::Changed), 1);
    EXPECT_TRUE(says(r.geometry[0], "construction"));
    EXPECT_FALSE(says(r.geometry[0], "shape"));
}

TEST_F(SketchDiffTest, addedGeometryAndConstraintsAreAdded)
{
    fill(_sketch, 2);
    Snapshot a(_sketch);
    int line = addLine(_sketch, 100);
    _sketch->addConstraint(distance(line, 10));
    Snapshot b(_sketch);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.geometry, Change::Added), 1);
    EXPECT_EQ(count(r.constraints, Change::Added), 1);
    EXPECT_EQ(count(r.geometry, Change::Same), 2);
    for (const auto& item : r.geometry) {
        if (item.change == Change::Added) {
            EXPECT_EQ(item.before, -1);
            EXPECT_EQ(item.after, line);
        }
    }
}

TEST_F(SketchDiffTest, aBSplineIsMatchedByItsIdAndAMovedPoleIsChanged)
{
    std::vector<Base::Vector3d> poles;
    poles.emplace_back(0, 0, 0);
    poles.emplace_back(10, 10, 0);
    poles.emplace_back(20, 0, 0);
    poles.emplace_back(30, 10, 0);
    std::vector<double> weights(4, 1.0);
    std::vector<double> knots {0.0, 1.0};
    std::vector<int> mults {4, 4};
    Part::GeomBSplineCurve spline(poles, weights, knots, mults, 3, false);
    addLine(_sketch, -40);
    int at = _sketch->addGeometry(&spline);
    Snapshot a(_sketch);
    {
        Snapshot b(_sketch);
        auto r = SketchDiff::compare(a.state(), b.state());
        EXPECT_TRUE(r.same());
    }
    Snapshot b(_sketch);
    static_cast<Part::GeomBSplineCurve*>(b.geo[at].get())->setPole(2, Base::Vector3d(10, 20, 0));
    auto r = SketchDiff::compare(a.state(), b.state());
    ASSERT_EQ(r.geometry.size(), 2u);
    EXPECT_EQ(r.geometry[at].change, Change::Changed);
    EXPECT_TRUE(says(r.geometry[at], "shape"));
    EXPECT_EQ(r.geometry[at].id, Sketcher::GeometryFacade::getId(a.geo[at].get()));
    EXPECT_EQ(count(r.geometry, Change::Same), 1);
}

TEST_F(SketchDiffTest, externalGeometryIsMatchedByItsIdAndConstraintsOnItByThatId)
{
    // the source: a sketch of two lines, whose edges this sketch takes
    auto source = static_cast<SketchObject*>(_doc->addObject("Sketcher::SketchObject", "Source"));
    addLine(source, 0);
    addLine(source, 50);
    _doc->recompute();
    int first = addLine(_sketch, 100);
    ASSERT_GE(_sketch->addExternal(source, "Edge1"), 0);
    ASSERT_GE(_sketch->addExternal(source, "Edge2"), 0);
    _doc->recompute();
    ASSERT_EQ(_sketch->ExternalGeo.getSize(), 4) << "the two axes and two edges";
    // a constraint on the second external line: GeoId -4
    auto on = std::make_unique<Constraint>();
    on->Type = Sketcher::Parallel;
    on->setElement(0, GeoElementId(first, PointPos::none));
    on->setElement(1, GeoElementId(Sketcher::GeoEnum::RefExt - 1, PointPos::none));
    _sketch->addConstraint(std::move(on));
    Snapshot a(_sketch);
    {
        Snapshot b(_sketch);
        auto r = SketchDiff::compare(a.state(), b.state());
        EXPECT_TRUE(r.same());
        EXPECT_EQ(r.external.size(), 2u) << "the axes are not listed";
    }
    // the first external goes: the second is GeoId -3 now
    ASSERT_EQ(_sketch->delExternal(0), 0);
    Snapshot b(_sketch);
    ASSERT_EQ(b.cons.size(), 1u);
    ASSERT_EQ(b.cons[0]->getGeoId(1), Sketcher::GeoEnum::RefExt);
    auto r = SketchDiff::compare(a.state(), b.state());
    EXPECT_EQ(count(r.external, Change::Removed), 1);
    EXPECT_EQ(count(r.external, Change::Same), 1);
    for (const auto& item : r.external) {
        if (item.change == Change::Removed) {
            EXPECT_EQ(item.before, 2) << "its place in ExternalGeo, the axes counted";
        }
    }
    EXPECT_EQ(count(r.constraints, Change::Same), 1) << "renumbered, not changed";
    // the source moves its edge: the external geometry's shape is changed
    Snapshot c(_sketch);
    static_cast<Part::GeomLineSegment*>(c.ext[2].get())
        ->setPoints(Base::Vector3d(50, 7, 0), Base::Vector3d(60, 12, 0));
    auto moved = SketchDiff::compare(b.state(), c.state());
    EXPECT_EQ(count(moved.external, Change::Changed), 1);
}

TEST_F(SketchDiffTest, aStateSavedWithoutConstraintIdsIsMatchedByOrderAndSaysSo)
{
    fill(_sketch, 3);
    // the list as a file written before constraints had ids reads it
    App::CapturedValue saved = App::captureValue(*_doc, _sketch->Constraints);
    ASSERT_TRUE(saved.ok);
    saved.fragment = std::regex_replace(saved.fragment, std::regex(R"((\s)Id="-?\d+")"), "$1");
    Sketcher::PropertyConstraintList old;
    App::restoreValue(old, saved);
    ASSERT_EQ(old.getSize(), 3);
    // a list on no sketch names geometry it cannot check: getValues() is
    // empty for it, getValuesForce() is what was read
    for (auto c : old.getValuesForce()) {
        ASSERT_EQ(c->Id, 0) << "a list on no sketch keeps what it read";
    }
    Snapshot now(_sketch);
    SketchDiff::State before = now.state();
    const auto& read = old.getValuesForce();
    before.constraints.assign(read.begin(), read.end());
    // against itself: all the same, by order
    auto self = SketchDiff::compare(before, before);
    EXPECT_TRUE(self.same());
    EXPECT_TRUE(self.constraintsByOrder);
    // against the sketch now, whose ids were given 1, 2, 3 in the same order
    auto r = SketchDiff::compare(before, now.state());
    EXPECT_TRUE(r.constraintsByOrder);
    EXPECT_EQ(count(r.constraints, Change::Same), 3);
    // and two states that both have ids are not by order
    EXPECT_FALSE(SketchDiff::compare(now.state(), now.state()).constraintsByOrder);
}

TEST_F(SketchDiffTest, theCostPerElementOf500IsAtMostTwiceThatOf50)
{
    auto perElement = [&](int n) {
        auto sketch =
            static_cast<SketchObject*>(_doc->addObject("Sketcher::SketchObject", "Timed"));
        fill(sketch, n);
        Snapshot a(sketch);
        Snapshot b(sketch);
        for (int i = 0; i < n; i += 10) {
            static_cast<Part::GeomLineSegment*>(b.geo[i].get())
                ->setPoints(Base::Vector3d(20.0 * i, 1, 0), Base::Vector3d(20.0 * i + 10, 1, 0));
            b.cons[i]->Name = "c" + std::to_string(i);
        }
        const auto sa = a.state();
        const auto sb = b.state();
        const int reps = 20000 / n;
        double best = 1e30;
        for (int round = 0; round < 5; ++round) {
            const auto start = std::chrono::steady_clock::now();
            for (int k = 0; k < reps; ++k) {
                auto r = SketchDiff::compare(sa, sb);
                EXPECT_EQ(count(r.geometry, Change::Changed), (n + 9) / 10);
            }
            const double us = std::chrono::duration<double, std::micro>(
                                  std::chrono::steady_clock::now() - start)
                                  .count();
            best = std::min(best, us / reps / (2.0 * n));
        }
        return best;
    };
    const double small = perElement(50);
    const double large = perElement(500);
    std::cout << "SketchDiff per element: 50 -> " << small << " us, 500 -> " << large << " us"
              << std::endl;
    EXPECT_LE(large, 2.0 * small);
}

}  // namespace
