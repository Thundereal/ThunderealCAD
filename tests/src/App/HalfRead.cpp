// SPDX-License-Identifier: LGPL-2.1-or-later

/** A document of which only a part could be read is not its file (register 1363).
 *
 * An exception out of an object's restore ended the reading of the objects, and
 * the document went on under the file's name: the next save wrote the part over
 * the whole. It stays open, for what there is of it to be saved, with no file of
 * its own, and says so.
 */

#include <gtest/gtest.h>

#include <stdexcept>
#include <string>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Reader.h>
#include <Base/Stream.h>

#include <src/App/InitApplication.h>

// In namespace App because the type system reads a registered name as
// <module>::<class> and tries to import the module for anything else.
namespace App
{

/// Throws as it is read, when told to
class TestHalfRead: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TestHalfRead);

public:
    enum class Throws
    {
        Nothing,
        OfOurs,
        Foreign
    };
    static Throws throws;
    static int times;        ///< how often; less than none: always
    static std::string who;  ///< which object

    TestHalfRead()
    {
        ADD_PROPERTY_TYPE(Value, (0), "Test", App::Prop_None, "a value");
    }
    App::PropertyInteger Value;

    void Restore(Base::XMLReader& reader) override
    {
        if (throws != Throws::Nothing && times != 0 && who == getNameInDocument()) {
            --times;
            if (throws == Throws::OfOurs) {
                THROWM(Base::TypeError, "not to be read")
            }
            throw std::logic_error("not to be read either");
        }
        App::DocumentObject::Restore(reader);
    }
    const char* getViewProviderName() const override
    {
        return "";
    }
};
TestHalfRead::Throws TestHalfRead::throws = TestHalfRead::Throws::Nothing;
int TestHalfRead::times = -1;
std::string TestHalfRead::who = "Second";

}  // namespace App

PROPERTY_SOURCE(App::TestHalfRead, App::DocumentObject)

namespace
{

using App::TestHalfRead;
using Throws = App::TestHalfRead::Throws;

class HalfReadTest: public ::testing::TestWithParam<Throws>
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        TestHalfRead::init();
    }

    void SetUp() override
    {
        TestHalfRead::throws = Throws::Nothing;
        TestHalfRead::times = -1;
        TestHalfRead::who = "Second";
        _dir = App::Application::getTempFileName("half-read");
        Base::FileInfo(_dir).createDirectory();
        _file = _dir + "/plan.TStd";
        auto doc = App::GetApplication().newDocument("Plan", "Plan");
        doc->addObject("App::FeatureTest", "First");
        auto obj = static_cast<TestHalfRead*>(doc->addObject("App::TestHalfRead", "Second"));
        obj->Value.setValue(2);
        auto third = static_cast<TestHalfRead*>(doc->addObject("App::TestHalfRead", "Third"));
        third->Value.setValue(3);
        doc->saveAs(_file.c_str());
        App::GetApplication().closeDocument(doc->getName());
        _whole = bytes(_file);
        EXPECT_FALSE(_whole.empty());
    }

    void TearDown() override
    {
        TestHalfRead::throws = Throws::Nothing;
        App::GetApplication().closeAllDocuments();
        Base::FileInfo(_dir).deleteDirectoryRecursive();
    }

    static std::string bytes(const std::string& path)
    {
        Base::ifstream in(Base::FileInfo(path), std::ios::in | std::ios::binary);
        return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    }

    /// The file, its second object not to be read
    App::Document* half()
    {
        TestHalfRead::throws = GetParam();
        auto doc = App::GetApplication().openDocument(_file.c_str());
        TestHalfRead::throws = Throws::Nothing;
        return doc;
    }

    std::string _dir;
    std::string _file;
    std::string _whole;
};

TEST_P(HalfReadTest, itStaysOpenAndIsNotItsFile)
{
    auto doc = half();
    ASSERT_TRUE(doc);
    EXPECT_TRUE(doc->getObject("First"));
    EXPECT_TRUE(doc->testStatus(App::Document::RestoreError));
    EXPECT_FALSE(doc->isSaved());
    EXPECT_STREQ(doc->FileName.getValue(), "");
    EXPECT_EQ(Base::FileInfo(doc->incompleteOf()).filePath(), Base::FileInfo(_file).filePath());
    EXPECT_NE(doc->incompleteWhy().find("not to be read"), std::string::npos);
    EXPECT_NE(doc->incompleteWhy().find("one object has only the defaults"), std::string::npos)
        << doc->incompleteWhy();
    EXPECT_NE(std::string(doc->Label.getValue()).find("(incomplete)"), std::string::npos);
    EXPECT_FALSE(App::GetApplication().getDocumentByPath(_file.c_str()));
}

TEST_P(HalfReadTest, theObjectsAfterItAreRead)
{
    auto doc = half();
    ASSERT_TRUE(doc);
    auto second = dynamic_cast<TestHalfRead*>(doc->getObject("Second"));
    auto third = dynamic_cast<TestHalfRead*>(doc->getObject("Third"));
    ASSERT_TRUE(second && third);
    EXPECT_EQ(second->Value.getValue(), 0);
    EXPECT_FALSE(second->testStatus(App::ObjectStatus::Restore));
    EXPECT_EQ(third->Value.getValue(), 3);
}

TEST_P(HalfReadTest, aSaveSaysWhyAndLeavesTheFile)
{
    auto doc = half();
    ASSERT_TRUE(doc);
    try {
        doc->save();
        ADD_FAILURE() << "saved";
    }
    catch (const Base::Exception& e) {
        EXPECT_NE(std::string(e.what()).find("plan.TStd"), std::string::npos) << e.what();
        EXPECT_NE(std::string(e.what()).find("another name"), std::string::npos) << e.what();
    }
    EXPECT_EQ(bytes(_file), _whole);
}

TEST_P(HalfReadTest, underAnotherNameItIsADocumentAsAny)
{
    auto doc = half();
    ASSERT_TRUE(doc);
    const std::string other = _dir + "/other.TStd";
    EXPECT_TRUE(doc->saveAs(other.c_str()));
    EXPECT_TRUE(doc->isSaved());
    EXPECT_EQ(doc->incompleteOf(), "");
    EXPECT_FALSE(doc->testStatus(App::Document::RestoreError));
    EXPECT_TRUE(doc->save());
    EXPECT_EQ(bytes(_file), _whole);
}

TEST_P(HalfReadTest, theFileOpensAgainWhole)
{
    auto doc = half();
    ASSERT_TRUE(doc);
    auto whole = App::GetApplication().openDocument(_file.c_str());
    ASSERT_TRUE(whole);
    EXPECT_NE(whole, doc);
    EXPECT_TRUE(whole->isSaved());
    EXPECT_EQ(whole->incompleteOf(), "");
    auto third = dynamic_cast<TestHalfRead*>(whole->getObject("Third"));
    ASSERT_TRUE(third);
    EXPECT_EQ(third->Value.getValue(), 3);
}

TEST_P(HalfReadTest, aLinkDoesNotTakeItForTheFile)
{
    // Another document links into the file, and is open first
    auto host = App::GetApplication().newDocument("Host", "Host");
    host->saveAs((_dir + "/host.TStd").c_str());
    auto whole = App::GetApplication().openDocument(_file.c_str());
    auto prop = dynamic_cast<App::PropertyXLink*>(
        host->addObject("App::FeatureTest", "Reader")
            ->addDynamicProperty("App::PropertyXLink", "Far"));
    ASSERT_TRUE(prop && whole);
    prop->setValue(whole->getObject("Third"));
    host->save();
    App::GetApplication().closeDocument(whole->getName());
    auto doc = half();
    ASSERT_TRUE(doc);
    EXPECT_EQ(prop->getValue(), nullptr);
    // Nor when the link is what opens it, for the one object it names
    const std::string file = host->FileName.getStrValue();
    App::GetApplication().closeAllDocuments();
    TestHalfRead::throws = GetParam();
    TestHalfRead::who = "Third";
    host = App::GetApplication().openDocument(file.c_str());
    TestHalfRead::throws = Throws::Nothing;
    ASSERT_TRUE(host);
    prop = dynamic_cast<App::PropertyXLink*>(
        host->getObject("Reader")->getPropertyByName("Far"));
    ASSERT_TRUE(prop);
    EXPECT_EQ(prop->getValue(), nullptr);
    EXPECT_TRUE(host->isSaved());
    EXPECT_TRUE(host->save());
    EXPECT_EQ(bytes(_file), _whole);
}

TEST_P(HalfReadTest, aRevertThatFailsLeavesWhatThereWas)
{
    auto doc = App::GetApplication().openDocument(_file.c_str());
    ASSERT_TRUE(doc);
    static_cast<TestHalfRead*>(doc->getObject("Third"))->Value.setValue(33);
    TestHalfRead::throws = GetParam();
    TestHalfRead::times = 1;
    EXPECT_ANY_THROW(App::GetApplication().restoreDocument(*doc));
    TestHalfRead::throws = Throws::Nothing;
    EXPECT_TRUE(doc->isSaved());
    EXPECT_FALSE(doc->testStatus(App::Document::RestoreError));
    auto third = dynamic_cast<TestHalfRead*>(doc->getObject("Third"));
    ASSERT_TRUE(third);
    EXPECT_EQ(third->Value.getValue(), 33);
    EXPECT_EQ(bytes(_file), _whole);
}

INSTANTIATE_TEST_SUITE_P(BothKinds, HalfReadTest,
                         ::testing::Values(Throws::OfOurs, Throws::Foreign));

}  // namespace
