// SPDX-License-Identifier: LGPL-2.1-or-later

/** The recompute passes over an object that waits for its inputs
 * (App::DocumentObject::waitsForInputs, register 297).
 *
 * What an object is made from may still be in the making outside the
 * document's recompute -- a TechDraw view's projection runs on a thread and
 * its end makes the view's dimensions and balloons. Made by the recompute
 * as well, such an object is made twice, the first time against inputs that
 * are not there yet. The engine asks the object, and one that waits is
 * passed over: not executed, not announced as recomputed, left touched for
 * the work it waits for, and not taken for one still touched after the
 * recompute (no second pass, no error). Nothing else changes: what it
 * depends on and what depends on it are made as before.
 */

#include <gtest/gtest.h>

#include <string>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>

#include <src/App/InitApplication.h>

// In namespace App because the type system reads a registered name as
// <module>::<class> and tries to import the module for anything else.
namespace App
{

/// Counts its executions; waits for its inputs when told to.
class TestWaitingFeature: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TestWaitingFeature);

public:
    TestWaitingFeature()
    {
        ADD_PROPERTY_TYPE(Value, (0), "Test", App::Prop_None, "an input property");
        ADD_PROPERTY_TYPE(Input, (nullptr), "Test", App::Prop_None, "what it is made from");
    }
    App::PropertyInteger Value;
    App::PropertyLink Input;

    int executed = 0;
    bool waits = false;

    App::DocumentObjectExecReturn* execute() override
    {
        ++executed;
        return App::DocumentObject::StdReturn;
    }
    bool waitsForInputs() const override
    {
        return waits;
    }
    const char* getViewProviderName() const override
    {
        return "";
    }
};

}  // namespace App

PROPERTY_SOURCE(App::TestWaitingFeature, App::DocumentObject)

namespace
{

using App::TestWaitingFeature;

class WaitsForInputsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        TestWaitingFeature::init();
    }

    TestWaitingFeature* add(const char* name, TestWaitingFeature* input)
    {
        auto obj = static_cast<TestWaitingFeature*>(
            _doc->addObject("App::TestWaitingFeature", name));
        obj->Input.setValue(input);
        return obj;
    }

    void SetUp() override
    {
        _docName = App::GetApplication().getUniqueDocumentName("waits");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        // base <- waiter <- above: the waiter is made from the base, and
        // what is above it from the waiter
        _base = add("base", nullptr);
        _waiter = add("waiter", _base);
        _above = add("above", _waiter);
        _doc->recompute();
        for (auto obj : {_base, _waiter, _above}) {
            obj->executed = 0;
        }
        _conn = _doc->signalRecomputedObject.connect(
            [this](const App::DocumentObject& obj) {
                if (&obj == _waiter) {
                    ++_waiterAnnounced;
                }
            });
    }

    void TearDown() override
    {
        _conn.disconnect();
        App::GetApplication().closeDocument(_docName.c_str());
    }

    std::string _docName;
    App::Document* _doc {};
    TestWaitingFeature* _base {};
    TestWaitingFeature* _waiter {};
    TestWaitingFeature* _above {};
    int _waiterAnnounced = 0;
    fastsignals::scoped_connection _conn;
};

TEST_F(WaitsForInputsTest, oneThatDoesNotWaitIsMadeAsBefore)
{
    _base->Value.setValue(1);
    _waiter->Value.setValue(1);
    _doc->recompute();

    EXPECT_EQ(_base->executed, 1);
    EXPECT_EQ(_waiter->executed, 1);
    EXPECT_EQ(_above->executed, 1);
    EXPECT_EQ(_waiterAnnounced, 1);
    EXPECT_FALSE(_waiter->isTouched());
}

TEST_F(WaitsForInputsTest, oneThatWaitsIsPassedOverAndLeftTouched)
{
    _waiter->waits = true;
    _base->Value.setValue(1);
    _waiter->Value.setValue(1);
    _above->Value.setValue(1);
    _doc->recompute();

    // not made against inputs not there yet, nor said to be
    EXPECT_EQ(_waiter->executed, 0);
    EXPECT_EQ(_waiterAnnounced, 0);
    // left for the work it waits for
    EXPECT_TRUE(_waiter->isTouched());
    // what it depends on and what depends on it are made, once: no second
    // pass for the one left touched
    EXPECT_EQ(_base->executed, 1);
    EXPECT_EQ(_above->executed, 1);
    EXPECT_FALSE(_base->isTouched());
    EXPECT_FALSE(_above->isTouched());
    // and it is no error
    EXPECT_FALSE(_waiter->isError());
    EXPECT_TRUE(_doc->getErrorDescription(_waiter) == nullptr);
}

TEST_F(WaitsForInputsTest, theWorkItWaitedForMakesItOnce)
{
    _waiter->waits = true;
    _waiter->Value.setValue(1);
    _doc->recompute();
    ASSERT_TRUE(_waiter->isTouched());

    // the inputs land: the work makes it, as TechDraw's callbacks do
    _waiter->waits = false;
    EXPECT_TRUE(_waiter->recomputeFeature());
    _waiter->purgeTouched();

    EXPECT_EQ(_waiter->executed, 1);
    EXPECT_EQ(_waiterAnnounced, 1);
    EXPECT_FALSE(_waiter->isTouched());
    // and the next recompute has nothing to do with it
    _doc->recompute();
    EXPECT_EQ(_waiter->executed, 1);
}

}  // namespace
