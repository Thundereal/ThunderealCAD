// SPDX-License-Identifier: LGPL-2.1-or-later

// A document being closed opens no transaction: what its objects' destructors
// write is not a step of anything.

#include <gtest/gtest.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/Transactions.h>
#include <Base/Interpreter.h>

#include <src/App/InitApplication.h>

#include <string>

namespace
{

class ClosedDocumentTransactionsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        Base::Interpreter().runString("import Part, PartDesign");
    }

    /// A document with a PartDesign body holding a SubShapeBinder bound to a
    /// box outside the body; its undo on, as a GUI document has it
    static std::string make(int round)
    {
        const std::string name =
            App::GetApplication().getUniqueDocumentName(("BinderClose" + std::to_string(round)).c_str());
        App::Document* doc = App::GetApplication().newDocument(name.c_str(), "testUser");
        doc->setUndoMode(1);
        Base::Interpreter().runString(
            ("import FreeCAD\n"
             "doc = FreeCAD.getDocument('" + name + "')\n"
             "box = doc.addObject('Part::Box', 'Box')\n"
             "body = doc.addObject('PartDesign::Body', 'Body')\n"
             "binder = body.newObject('PartDesign::SubShapeBinder', 'Binder')\n"
             "binder.Support = [(box, ('Face1',))]\n"
             "doc.recompute()\n")
                .c_str());
        return name;
    }
};

}  // namespace

// The closes of a document holding a SubShapeBinder left one App::Transaction
// each, never freed (the Mac mini's `leaks` on the scanner, 2026-12-06): the
// binder's destructor resets its _CopiedLink (SubShapeBinder::
// clearCopiedObjects), Part::Feature::onBeforeChange opens an implicit
// transaction for it, and the document's undo stack has been cleared by then
// (~Document: clearUndos(), then clearDocument()).
TEST_F(ClosedDocumentTransactionsTest, aClosedDocumentWithABinderLeavesNoTransaction)
{
    // One round first: whatever the first document of the process leaves
    // once (a module's own) is not counted
    App::GetApplication().closeDocument(make(0).c_str());
    const long before = App::Transaction::liveCount();
    constexpr int rounds = 10;
    for (int i = 1; i <= rounds; ++i) {
        App::GetApplication().closeDocument(make(i).c_str());
    }
    EXPECT_EQ(App::Transaction::liveCount(), before)
        << "transactions alive after " << rounds << " closes of a document with a binder";
}

// The same with a transaction of the user's still open at the close (it is
// committed by ~Document's clearUndos, and freed with the stack), and for
// documents closed together by closeAllDocuments.
TEST_F(ClosedDocumentTransactionsTest, closedWithAnOpenStepOrAllTogetherLeavesNoTransaction)
{
    App::GetApplication().closeDocument(make(0).c_str());
    const long before = App::Transaction::liveCount();
    for (int i = 1; i <= 5; ++i) {
        const std::string name = make(i);
        App::Document* doc = App::GetApplication().getDocument(name.c_str());
        doc->openTransaction("an edit still open");
        Base::Interpreter().runString(
            ("FreeCAD.getDocument('" + name + "').getObject('Box').Length = 12\n").c_str());
        App::GetApplication().closeDocument(name.c_str());
    }
    EXPECT_EQ(App::Transaction::liveCount(), before) << "after 5 closes with a step open";
    for (int i = 6; i <= 9; ++i) {
        make(i);
    }
    App::GetApplication().closeAllDocuments();
    EXPECT_EQ(App::Transaction::liveCount(), before) << "after closeAllDocuments of 4";
}
