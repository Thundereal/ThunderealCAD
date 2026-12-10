// SPDX-License-Identifier: LGPL-2.1-or-later

// A constraint's Id (docs/ConstraintIds.md): what the constraint is, saved
// with the file, unique in its sketch and never given twice.

#include <gtest/gtest.h>

#include <algorithm>
#include <chrono>
#include <iostream>
#include <regex>
#include <set>
#include <string>
#include <vector>

#include <FCConfig.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/TransactionValue.h>
#include <Base/FileInfo.h>
#include <Mod/Part/App/Geometry.h>
#include <Mod/Sketcher/App/Constraint.h>
#include <Mod/Sketcher/App/GeoEnum.h>
#include <Mod/Sketcher/App/SketchObject.h>
#include <src/App/InitApplication.h>

namespace
{

using Sketcher::Constraint;
using Sketcher::GeoElementId;
using Sketcher::PointPos;
using Sketcher::SketchObject;

class ConstraintIdTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _docName = App::GetApplication().getUniqueDocumentName("cid");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _doc->setUndoMode(1);
        _sketch = newSketch(_doc);
    }

    void TearDown() override
    {
        for (auto& name : _others) {
            if (App::GetApplication().getDocument(name.c_str())) {
                App::GetApplication().closeDocument(name.c_str());
            }
        }
        if (App::GetApplication().getDocument(_docName.c_str())) {
            App::GetApplication().closeDocument(_docName.c_str());
        }
    }

    static SketchObject* newSketch(App::Document* doc)
    {
        return static_cast<SketchObject*>(doc->addObject("Sketcher::SketchObject", "Sketch"));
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

    static std::vector<long> ids(const SketchObject* sketch)
    {
        std::vector<long> out;
        for (auto c : sketch->Constraints.getValues()) {
            out.push_back(c->Id);
        }
        return out;
    }

    /// Three lines; on the first a horizontal, on the second a distance of
    /// 10, on the third a horizontal and a distance of 12
    void fill(SketchObject* sketch)
    {
        int a = addLine(sketch, 0);
        int b = addLine(sketch, 20);
        int c = addLine(sketch, 40);
        sketch->addConstraint(horizontal(a));
        sketch->addConstraint(distance(b, 10));
        sketch->addConstraint(horizontal(c));
        sketch->addConstraint(distance(c, 12));
    }

    /// `fragment` as a file written before constraints had ids
    static std::string withoutIds(const std::string& fragment)
    {
        return std::regex_replace(fragment, std::regex(R"((\s)Id="-?\d+")"), "$1");
    }

    std::string tempPath(const char* name)
    {
        return Base::FileInfo::getTempPath() + _docName + "-" + name + ".FCStd";
    }

    std::string _docName;
    std::vector<std::string> _others;
    App::Document* _doc {};
    SketchObject* _sketch {};
};

void expectUniqueAndGiven(const std::vector<long>& ids)
{
    std::set<long> seen;
    for (long id : ids) {
        EXPECT_GT(id, 0);
        EXPECT_TRUE(seen.insert(id).second) << "id " << id << " given twice";
    }
}

TEST_F(ConstraintIdTest, everyConstraintHasAnIdOfItsOwn)
{
    fill(_sketch);
    auto given = ids(_sketch);
    ASSERT_EQ(given.size(), 4u);
    expectUniqueAndGiven(given);
}

TEST_F(ConstraintIdTest, aValueEditKeepsTheIds)
{
    fill(_sketch);
    auto before = ids(_sketch);
    _sketch->setDatum(1, 15.0);
    EXPECT_DOUBLE_EQ(_sketch->Constraints.getValues()[1]->getValue(), 15.0);
    EXPECT_EQ(ids(_sketch), before);
}

TEST_F(ConstraintIdTest, aDeletionThatRenumbersTheGeometryKeepsTheIds)
{
    fill(_sketch);
    auto before = ids(_sketch);
    // The first line goes, and its horizontal with it; the others' GeoIds
    // move down by one
    ASSERT_EQ(_sketch->delGeometry(0), 0);
    auto after = ids(_sketch);
    ASSERT_EQ(after.size(), 3u);
    EXPECT_EQ(after, std::vector<long>(before.begin() + 1, before.end()));
    EXPECT_EQ(_sketch->Constraints.getValues()[0]->getGeoId(0), 0);
}

TEST_F(ConstraintIdTest, undoAndRedoKeepTheIds)
{
    fill(_sketch);
    auto before = ids(_sketch);
    _doc->openTransaction("add");
    _sketch->addConstraint(horizontal(1));
    _doc->commitTransaction();
    auto added = ids(_sketch);
    ASSERT_EQ(added.size(), 5u);
    expectUniqueAndGiven(added);

    ASSERT_TRUE(_doc->undo());
    EXPECT_EQ(ids(_sketch), before);
    ASSERT_TRUE(_doc->redo());
    EXPECT_EQ(ids(_sketch), added);

    // An add undone gives its id to no one: the next add's is above it
    ASSERT_TRUE(_doc->undo());
    _doc->openTransaction("another");
    _sketch->addConstraint(distance(0, 3));
    _doc->commitTransaction();
    EXPECT_GT(ids(_sketch).back(), added.back());
}

TEST_F(ConstraintIdTest, saveAndReloadKeepTheIds)
{
    fill(_sketch);
    auto before = ids(_sketch);
    const std::string path = tempPath("reload");
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    const std::string name = _doc->getName();
    App::GetApplication().closeDocument(name.c_str());
    auto doc = App::GetApplication().openDocument(path.c_str());
    ASSERT_TRUE(doc);
    _others.emplace_back(doc->getName());
    auto sketch = static_cast<SketchObject*>(doc->getObject("Sketch"));
    ASSERT_TRUE(sketch);
    EXPECT_EQ(ids(sketch), before);
    Base::FileInfo(path).deleteFile();
}

TEST_F(ConstraintIdTest, aCapturedValueReadBackKeepsTheIds)
{
    fill(_sketch);
    auto before = ids(_sketch);
    auto value = App::captureValue(*_doc, _sketch->Constraints);
    ASSERT_TRUE(value.ok);
    EXPECT_NE(value.fragment.find(" Id=\""), std::string::npos) << value.fragment;
    App::restoreValue(_sketch->Constraints, value);
    EXPECT_EQ(ids(_sketch), before);
}

TEST_F(ConstraintIdTest, aCopyIsANewConstraintAndACloneTheSame)
{
    fill(_sketch);
    const Constraint* first = _sketch->Constraints.getValues()[0];
    std::unique_ptr<Constraint> clone(first->clone());
    std::unique_ptr<Constraint> copy(first->copy());
    EXPECT_EQ(clone->Id, first->Id);
    EXPECT_EQ(copy->Id, 0);
}

TEST_F(ConstraintIdTest, aConstraintAddedIsNewEvenWhenReadOffTheSketch)
{
    fill(_sketch);
    auto before = ids(_sketch);
    // What a script does: take one of the sketch's constraints and add it
    std::unique_ptr<Constraint> again(_sketch->Constraints.getValues()[2]->clone());
    _sketch->addConstraint(std::move(again));
    auto after = ids(_sketch);
    ASSERT_EQ(after.size(), 5u);
    expectUniqueAndGiven(after);
    EXPECT_EQ(std::vector<long>(after.begin(), after.end() - 1), before);
}

TEST_F(ConstraintIdTest, aListSetWithADuplicateIdRenumbersTheSecond)
{
    fill(_sketch);
    auto before = ids(_sketch);
    std::vector<Constraint*> list;
    for (auto c : _sketch->Constraints.getValues()) {
        list.push_back(c->clone());
    }
    list.push_back(_sketch->Constraints.getValues()[0]->clone());
    _sketch->Constraints.setValues(std::move(list));
    auto after = ids(_sketch);
    ASSERT_EQ(after.size(), 5u);
    expectUniqueAndGiven(after);
    EXPECT_EQ(std::vector<long>(after.begin(), after.end() - 1), before);
}

TEST_F(ConstraintIdTest, aPastedSketchsConstraintsAreNew)
{
    fill(_sketch);
    auto other = newSketch(_doc);
    addLine(other, 0);
    addLine(other, 20);
    addLine(other, 40);
    other->addConstraint(horizontal(0));
    auto own = ids(other);
    ASSERT_EQ(other->addCopyOfConstraints(*_sketch), 4);
    auto after = ids(other);
    ASSERT_EQ(after.size(), 5u);
    expectUniqueAndGiven(after);
    EXPECT_EQ(after[0], own[0]);
}

TEST_F(ConstraintIdTest, anOldFileIsNumberedInOrderAndKeepsItOnTheNextSave)
{
    fill(_sketch);
    auto value = App::captureValue(*_doc, _sketch->Constraints);
    ASSERT_TRUE(value.ok);
    value.fragment = withoutIds(value.fragment);
    ASSERT_EQ(value.fragment.find(" Id=\""), std::string::npos) << value.fragment;

    auto old = newSketch(_doc);
    addLine(old, 0);
    addLine(old, 20);
    addLine(old, 40);
    App::restoreValue(old->Constraints, value);
    EXPECT_EQ(ids(old), (std::vector<long> {1, 2, 3, 4}));

    // Written with them at the next save, and read back the same
    const std::string oldName = old->getNameInDocument();
    const std::string path = tempPath("old");
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    const std::string name = _doc->getName();
    App::GetApplication().closeDocument(name.c_str());
    auto doc = App::GetApplication().openDocument(path.c_str());
    ASSERT_TRUE(doc);
    _others.emplace_back(doc->getName());
    auto reread = static_cast<SketchObject*>(doc->getObject(oldName.c_str()));
    ASSERT_TRUE(reread);
    EXPECT_EQ(ids(reread), (std::vector<long> {1, 2, 3, 4}));
    Base::FileInfo(path).deleteFile();
}

TEST_F(ConstraintIdTest, aStoredOldValueReadsTheSameTwiceAndMovesNoCountBack)
{
    fill(_sketch);
    // More given than the old value holds -- an add, undone -- and the
    // live ids not 1..4: the first deleted, another added
    _doc->openTransaction("add");
    _sketch->addConstraint(horizontal(1));
    _doc->commitTransaction();
    ASSERT_TRUE(_doc->undo());
    ASSERT_EQ(_sketch->delConstraint(0), 0);
    _sketch->addConstraint(horizontal(0));
    auto live = ids(_sketch);
    ASSERT_EQ(live.size(), 4u);
    ASSERT_NE(live, (std::vector<long> {1, 2, 3, 4}));
    const long highest = *std::max_element(live.begin(), live.end());

    auto value = App::captureValue(*_doc, _sketch->Constraints);
    ASSERT_TRUE(value.ok);
    value.fragment = withoutIds(value.fragment);
    App::restoreValue(_sketch->Constraints, value);
    auto first = ids(_sketch);
    App::restoreValue(_sketch->Constraints, value);
    EXPECT_EQ(ids(_sketch), first);
    EXPECT_EQ(first, (std::vector<long> {1, 2, 3, 4}));

    // Reading it noted the numbers it holds, and lowered nothing: the next
    // id given is above every one given before
    _sketch->addConstraint(distance(0, 3));
    EXPECT_GT(ids(_sketch).back(), highest);
}

TEST_F(ConstraintIdTest, aCopiedSketchKeepsItsIdsAndGivesNewOnesAboveThem)
{
    fill(_sketch);
    auto before = ids(_sketch);
    auto copies = _doc->copyObject({_sketch});
    ASSERT_EQ(copies.size(), 1u);
    auto copy = static_cast<SketchObject*>(copies[0]);
    EXPECT_EQ(ids(copy), before);

    copy->addConstraint(distance(0, 3));
    auto after = ids(copy);
    ASSERT_EQ(after.size(), 5u);
    expectUniqueAndGiven(after);
    EXPECT_EQ(ids(_sketch), before);
}

// docs/ConstraintIds.md, the cost: setting a list whose ids are all given
// and all different is one pass. Reported, not judged: the commit gives the
// numbers before and after.
TEST_F(ConstraintIdTest, setValuesOnALargeSketch)
{
    const int lines = 1000;
    std::vector<Part::Geometry*> geos;
    for (int i = 0; i < lines; ++i) {
        auto line = new Part::GeomLineSegment();
        line->setPoints(Base::Vector3d(i * 20.0, 0, 0), Base::Vector3d(i * 20.0 + 10, 5, 0));
        geos.push_back(line);
    }
    _sketch->addGeometry(geos);
    for (auto g : geos) {
        delete g;
    }
    std::vector<Constraint*> list;
    for (int i = 0; i < lines; ++i) {
        list.push_back(horizontal(i).release());
        list.push_back(distance(i, 10).release());
    }
    _sketch->Constraints.setValues(std::move(list));
    ASSERT_EQ(_sketch->Constraints.getSize(), 2 * lines);

    const int rounds = 20;
    auto start = std::chrono::steady_clock::now();
    for (int r = 0; r < rounds; ++r) {
        _sketch->Constraints.setValues(_sketch->Constraints.getValues());
    }
    auto us = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now()
                                                                    - start)
                  .count();
    std::cout << "[ cost     ] setValues of " << 2 * lines
              << " constraints: " << static_cast<double>(us) / rounds << " us a call" << std::endl;
    expectUniqueAndGiven(ids(_sketch));
}

}  // namespace
