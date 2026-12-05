// SPDX-License-Identifier: LGPL-2.1-or-later

// A link into another document, its owner's document closed: the linked
// object's in list lets go of the owner.
//
// A document that goes marks its objects as being destroyed and deletes
// them, and a link property of an object so marked leaves its back link
// alone -- right inside one document, whose objects go together. A link
// into another document has to let go before that, when the document's
// deletion is announced. The links a DocInfo holds did
// (DocInfo::slotDeleteDocument); the ones made while the owner's or the
// linked document had no file have no DocInfo, and their branch
// (DocInfo::slotDeleteUntracked) only forgot them: the linked object kept
// the deleted owner in its in list, and whoever read the list next read
// freed memory. A user met it as a crash (dell, 2026-12-05): a link to a
// body of a document not saved, the link's document closed, then anything
// of the body selected -- the tree asking for the object's group walked the
// in list.
//
// The size of the in list is asked before anything in it is looked at, so
// on the code before the fix these fail and do not crash.

#include "gtest/gtest.h"

#include <filesystem>
#include <string>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/PropertyLinks.h"
#include <src/App/InitApplication.h>

namespace fs = std::filesystem;

class XLinkOwnerClosedTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        auto& app = App::GetApplication();
        app.closeAllDocuments();
        _dir = fs::temp_directory_path()
            / ("fc-xlink-owner-closed-" + std::to_string(::testing::UnitTest::GetInstance()->random_seed())
               + "-" + ::testing::UnitTest::GetInstance()->current_test_info()->name());
        fs::remove_all(_dir);
        fs::create_directories(_dir);
        _linked = app.newDocument("OwnerClosedLinked", "test");
        _bolt = _linked->addObject("App::FeaturePython", "Bolt");
        _owner = app.newDocument("OwnerClosedOwner", "test");
        _holder = _owner->addObject("App::FeaturePython", "Holder");
    }

    void TearDown() override
    {
        App::GetApplication().closeAllDocuments();
        std::error_code ec;
        fs::remove_all(_dir, ec);
    }

    void save(App::Document* doc)
    {
        const fs::path file = _dir / (std::string(doc->getName()) + ".FCStd");
        ASSERT_TRUE(doc->saveAs(file.string().c_str()));
    }

    /// The holder's link set to the bolt
    void link()
    {
        auto prop = dynamic_cast<App::PropertyXLink*>(
            _holder->addDynamicProperty("App::PropertyXLink", "Link"));
        ASSERT_NE(prop, nullptr);
        prop->setValue(_bolt);
        ASSERT_EQ(owners(), 1U);
    }

    /// How many objects the bolt's in list names: counted, nothing in it read
    std::size_t owners() const
    {
        return _bolt->getInList().size();
    }

    void closeOwner()
    {
        const std::string name = _owner->getName();
        _owner = nullptr;
        _holder = nullptr;
        ASSERT_TRUE(App::GetApplication().closeDocument(name.c_str()));
    }

    /// Nothing names the bolt any more, and its document works on
    void expectLetGo()
    {
        ASSERT_EQ(owners(), 0U);
        _bolt->touch();
        _linked->recompute();
        EXPECT_EQ(owners(), 0U);
        EXPECT_TRUE(_bolt->getInListEx(true).empty());
    }

    fs::path _dir;
    App::Document* _linked {};
    App::Document* _owner {};
    App::DocumentObject* _bolt {};
    App::DocumentObject* _holder {};
};

TEST_F(XLinkOwnerClosedTest, neitherDocumentSaved)
{
    link();
    closeOwner();
    expectLetGo();
}

TEST_F(XLinkOwnerClosedTest, theLinkedDocumentSavedTheOwnersNot)
{
    save(_linked);
    link();
    closeOwner();
    expectLetGo();
}

TEST_F(XLinkOwnerClosedTest, theOwnersDocumentSavedTheLinkedNot)
{
    save(_owner);
    link();
    closeOwner();
    expectLetGo();
}

// The control: with a file each the link has a DocInfo, which always let go.
TEST_F(XLinkOwnerClosedTest, bothDocumentsSaved)
{
    save(_linked);
    save(_owner);
    link();
    closeOwner();
    expectLetGo();
}

// A link with sub-elements is a list of links, each a child of the list.
TEST_F(XLinkOwnerClosedTest, aLinkWithSubElementsNeitherDocumentSaved)
{
    auto prop = dynamic_cast<App::PropertyXLinkSubList*>(
        _holder->addDynamicProperty("App::PropertyXLinkSubList", "Subs"));
    ASSERT_NE(prop, nullptr);
    prop->setValue(_bolt, std::vector<std::string> {"Face1"});
    ASSERT_EQ(owners(), 1U);
    closeOwner();
    expectLetGo();
}

// And the owner removed alone, its document staying: that always let go.
TEST_F(XLinkOwnerClosedTest, theOwnerRemovedItsDocumentStaying)
{
    link();
    _owner->removeObject("Holder");
    _holder = nullptr;
    EXPECT_EQ(owners(), 0U);
}

// A link to an element of the object.
TEST_F(XLinkOwnerClosedTest, aLinkToAnElementNeitherDocumentSaved)
{
    auto prop = dynamic_cast<App::PropertyXLinkSub*>(
        _holder->addDynamicProperty("App::PropertyXLinkSub", "Sub"));
    ASSERT_NE(prop, nullptr);
    prop->setValue(_bolt, std::vector<std::string> {"Face1"});
    ASSERT_EQ(owners(), 1U);
    closeOwner();
    expectLetGo();
}

// A list of links, each a child of the list as well.
TEST_F(XLinkOwnerClosedTest, aListOfLinksNeitherDocumentSaved)
{
    auto prop = dynamic_cast<App::PropertyXLinkList*>(
        _holder->addDynamicProperty("App::PropertyXLinkList", "List"));
    ASSERT_NE(prop, nullptr);
    prop->setValues(std::vector<App::DocumentObject*> {_bolt});
    ASSERT_EQ(owners(), 1U);
    closeOwner();
    expectLetGo();
}

// The owner made in a transaction of its document, committed: the
// transaction holds no object that was added, and the close lets go.
TEST_F(XLinkOwnerClosedTest, theOwnerMadeInACommittedTransaction)
{
    _owner->setUndoMode(1);
    _owner->openTransaction("make a holder");
    _holder = _owner->addObject("App::FeaturePython", "Made");
    link();
    _owner->commitTransaction();
    closeOwner();
    expectLetGo();
}

// The same with the transaction still open at the close.
TEST_F(XLinkOwnerClosedTest, theOwnerMadeInATransactionStillOpen)
{
    _owner->setUndoMode(1);
    _owner->openTransaction("make a holder");
    _holder = _owner->addObject("App::FeaturePython", "Made");
    link();
    closeOwner();
    expectLetGo();
}

// The owner removed in a transaction: the transaction keeps the object, for
// an undo, and the object's link was let go when it was removed. Closed so,
// nothing names the bolt.
TEST_F(XLinkOwnerClosedTest, theOwnerRemovedInATransactionThenTheDocumentClosed)
{
    link();
    _owner->setUndoMode(1);
    _owner->openTransaction("remove the holder");
    _owner->removeObject("Holder");
    _owner->commitTransaction();
    EXPECT_EQ(owners(), 0U);
    closeOwner();
    expectLetGo();
}

// The linked document's own undo and redo after the owner's document went.
TEST_F(XLinkOwnerClosedTest, undoAndRedoInTheLinkedDocumentAfterTheClose)
{
    _linked->setUndoMode(1);
    link();
    _linked->openTransaction("add a nut");
    _linked->addObject("App::FeaturePython", "Nut");
    _linked->commitTransaction();
    closeOwner();
    ASSERT_EQ(owners(), 0U);
    EXPECT_TRUE(_linked->undo());
    EXPECT_EQ(_linked->getObject("Nut"), nullptr);
    EXPECT_TRUE(_linked->redo());
    EXPECT_NE(_linked->getObject("Nut"), nullptr);
    expectLetGo();
}

// The other direction, as ecba981fee left it: the LINKED document closed,
// the owner's staying. The link lets go of the deleted object and can be
// read.
TEST_F(XLinkOwnerClosedTest, theLinkedDocumentClosedTheOwnersStaying)
{
    link();
    auto prop = dynamic_cast<App::PropertyXLink*>(_holder->getPropertyByName("Link"));
    ASSERT_NE(prop, nullptr);
    const std::string name = _linked->getName();
    _linked = nullptr;
    _bolt = nullptr;
    ASSERT_TRUE(App::GetApplication().closeDocument(name.c_str()));
    EXPECT_EQ(prop->getValue(), nullptr);
    EXPECT_TRUE(_holder->getOutList().empty());
    _owner->recompute();
    EXPECT_EQ(prop->getValue(), nullptr);
}

// Every document closed at once, the link still set: whichever of the two
// goes first, nothing is read that is gone and nothing is left. The linked
// document made first, as in every case above ...
TEST_F(XLinkOwnerClosedTest, allDocumentsClosedTheLinkedMadeFirst)
{
    link();
    _linked = _owner = nullptr;
    _bolt = _holder = nullptr;
    App::GetApplication().closeAllDocuments();
    EXPECT_TRUE(App::GetApplication().getDocuments().empty());
}

// ... and the owner's document made first. Then the same pair made again
// and the owner's closed alone: the set of the links without a DocInfo
// holds nothing of the documents that went.
TEST_F(XLinkOwnerClosedTest, allDocumentsClosedTheOwnersMadeFirst)
{
    auto& app = App::GetApplication();
    app.closeAllDocuments();
    for (int round = 0; round < 2; ++round) {
        _owner = app.newDocument("OwnerClosedOwner", "test");
        _holder = _owner->addObject("App::FeaturePython", "Holder");
        _linked = app.newDocument("OwnerClosedLinked", "test");
        _bolt = _linked->addObject("App::FeaturePython", "Bolt");
        link();
        if (round == 0) {
            _linked = _owner = nullptr;
            _bolt = _holder = nullptr;
            app.closeAllDocuments();
            EXPECT_TRUE(app.getDocuments().empty());
        }
        else {
            closeOwner();
            expectLetGo();
        }
    }
}
