// SPDX-License-Identifier: LGPL-2.1-or-later

/** What an object being made anew does with the refusal of a lost value
 * (App::DocumentObject::takeLostRead(), register 1304).
 *
 * The refusal is an exception and a note: the exception ends an execute() that
 * lets it through, the note tells of one that does not. A cancel and a memory
 * that is gone are more than either; the expressions of output properties read
 * as the others do; and an object made inside another's execute() has a note of
 * its own.
 */

#include <gtest/gtest.h>

#include <functional>
#include <new>
#include <string>

#include <BRepPrimAPI_MakeBox.hxx>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/ExpressionParser.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <Base/Exception.h>
#include <Mod/Part/App/PartFeature.h>

#include <src/App/InitApplication.h>

// In namespace App because the type system reads a registered name as
// <module>::<class> and tries to import the module for anything else.
namespace App
{

/// Does in execute() what the test says
class TestLostReader: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TestLostReader);

public:
    TestLostReader()
    {
        ADD_PROPERTY_TYPE(Source, (nullptr), "Test", App::Prop_None, "what it reads");
        ADD_PROPERTY_TYPE(Given, (0), "Test", App::Prop_None, "an input");
        ADD_PROPERTY_TYPE(Told, (7), "Test", App::Prop_Output, "set by an expression");
    }
    App::PropertyLink Source;
    App::PropertyInteger Given;
    App::PropertyFloat Told;

    std::function<void()> run;

    App::DocumentObjectExecReturn* execute() override
    {
        if (run) {
            run();
        }
        return App::DocumentObject::StdReturn;
    }
    const char* getViewProviderName() const override
    {
        return "";
    }
};

}  // namespace App

PROPERTY_SOURCE(App::TestLostReader, App::DocumentObject)

namespace
{

using App::TestLostReader;

class LostReadsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        Base::Type::importModule("Part");
        TestLostReader::init();
    }

    void SetUp() override
    {
        _docName = App::GetApplication().getUniqueDocumentName("lost");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _plain = static_cast<Part::Feature*>(_doc->addObject("Part::Feature", "Plain"));
        _plain->Shape.setValue(BRepPrimAPI_MakeBox(1.0, 2.0, 3.0).Shape());
        _first = add("First");
        _second = add("Second");
        _doc->recompute();
        EXPECT_TRUE(_first->isValid());
        _plain->Shape.setValue(TopoDS_Shape());
        _plain->Shape.docFileNotThere(std::string("Plain.Shape.brp"));
        _doc->recompute();
        EXPECT_FALSE(_plain->isValid());
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_docName.c_str());
    }

    TestLostReader* add(const char* name)
    {
        auto obj = static_cast<TestLostReader*>(_doc->addObject("App::TestLostReader", name));
        obj->Source.setValue(_plain);
        // Not to be written in execute()
        obj->Given.setStatus(App::Property::Input, true);
        return obj;
    }

    /// Reads the lost shape, and takes the refusal for nothing
    void readCarelessly()
    {
        try {
            _plain->Shape.getShape();
        }
        catch (const Base::Exception&) {
            ++_refused;
        }
    }

    /// Whether the document's recompute ends in an exception of this kind
    template<class E>
    bool recomputeThrows()
    {
        try {
            _doc->recompute();
        }
        catch (const E&) {
            return true;
        }
        return false;
    }

    std::string whyOf(const App::DocumentObject* obj)
    {
        return obj->isValid() ? "" : obj->getStatusString();
    }

    App::Document* _doc {};
    std::string _docName;
    Part::Feature* _plain {};
    TestLostReader* _first {};
    TestLostReader* _second {};
    int _refused {0};
    const std::string _why = "Plain: its stored shape is missing in the file";
};

TEST_F(LostReadsTest, oneThatTakesTheRefusalForNothingIsInError)
{
    _first->run = [this]() { readCarelessly(); };
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(_refused, 1);
    EXPECT_EQ(whyOf(_first), _why);
}

TEST_F(LostReadsTest, aCancelAfterTheRefusalStopsTheRecompute)
{
    int second = 0;
    _second->Source.setValue(_first);
    _doc->recompute();
    _first->run = [this]() {
        readCarelessly();
        THROWM(Base::AbortException, "cancelled");
    };
    _second->run = [&second]() { ++second; };
    _first->touch();
    _second->touch();
    EXPECT_TRUE(recomputeThrows<Base::AbortException>());
    EXPECT_EQ(_refused, 1);
    EXPECT_EQ(second, 0);
    EXPECT_NE(whyOf(_first), _why);
}

TEST_F(LostReadsTest, noMemoryAfterTheRefusalIsSaidAsThat)
{
    _first->run = [this]() {
        readCarelessly();
        throw Base::MemoryException();
    };
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_first), "Out of memory exception");
}

TEST_F(LostReadsTest, theExpressionOfAnOutputIsRefusedToo)
{
    _first->setExpression(App::ObjectIdentifier(_first->Told),
                          App::Expression::parse(_first, "Plain.Shape.Volume / 1 mm^3 + 1"));
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_first), _why);
    EXPECT_DOUBLE_EQ(_first->Told.getValue(), 7.0);
}

TEST_F(LostReadsTest, theExpressionOfAnOutputDoesNotReadItsOwnLostValue)
{
    auto prop = dynamic_cast<App::PropertyFloat*>(
        _plain->addDynamicProperty("App::PropertyFloat", "Told", "Test", "", App::Prop_Output));
    ASSERT_TRUE(prop);
    prop->setValue(7.0);
    _plain->setExpression(App::ObjectIdentifier(*prop),
                          App::Expression::parse(_plain, "Shape.Volume / 1 mm^3 + 1"));
    _plain->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_plain), _why);
    EXPECT_DOUBLE_EQ(prop->getValue(), 7.0);
}

TEST_F(LostReadsTest, oneMadeInsideAnotherHasANoteOfItsOwn)
{
    _second->Source.setValue(nullptr);
    _doc->recompute();
    _first->run = [this]() {
        readCarelessly();
        _doc->recomputeFeature(_second);
    };
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(_refused, 1);
    EXPECT_EQ(whyOf(_first), _why);
    EXPECT_TRUE(_second->isValid());
}

TEST_F(LostReadsTest, theOneInsideDoesNotBlameTheOther)
{
    _first->run = [this]() { _doc->recomputeFeature(_second); };
    _second->run = [this]() { readCarelessly(); };
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_second), _why);
    EXPECT_TRUE(_first->isValid()) << whyOf(_first);
}

TEST_F(LostReadsTest, theNextOneIsNotBlamedForAnInputWritten)
{
    // First writes its input and reads what is lost: the note comes first
    _first->run = [this]() {
        try {
            _first->Given.setValue(3);
        }
        catch (const Base::Exception&) {
        }
        readCarelessly();
    };
    _first->touch();
    _second->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_first), _why);
    EXPECT_TRUE(_second->isValid()) << whyOf(_second);
}

TEST_F(LostReadsTest, norForOneThatEndedInAnException)
{
    _first->run = [this]() {
        try {
            _first->Given.setValue(3);
        }
        catch (const Base::Exception&) {
        }
        THROWM(Base::RuntimeError, "something else");
    };
    _first->touch();
    _second->touch();
    _doc->recompute();
    EXPECT_FALSE(_first->isValid());
    EXPECT_TRUE(_second->isValid()) << whyOf(_second);
}

TEST_F(LostReadsTest, theBoundingBoxIsRefused)
{
    bool refused = false;
    _first->run = [&]() {
        try {
            _plain->Shape.getBoundingBox();
        }
        catch (const Base::Exception&) {
            refused = true;
        }
    };
    _first->touch();
    _doc->recompute();
    EXPECT_TRUE(refused);
    EXPECT_EQ(whyOf(_first), _why);
    EXPECT_FALSE(_plain->Shape.getBoundingBox().IsValid());  // to who only looks
}

TEST_F(LostReadsTest, theNamesOfItsElementsAreNotTakenEither)
{
    _first->run = [this]() { _plain->Shape.getComplexData(); };
    _first->touch();
    _doc->recompute();
    EXPECT_EQ(whyOf(_first), _why);
}

}  // namespace
