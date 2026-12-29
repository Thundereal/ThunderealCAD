// SPDX-License-Identifier: LGPL-2.1-or-later

// The transaction log, phase 1 (docs/TransactionLogJournal.md sec 15): what a
// commit writes to the store, the pending-after rule of sec 20.2, and the
// promise that matters -- a log replays to an identical document.

#include "gtest/gtest.h"

#include <algorithm>
#include <chrono>
#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <map>
#include <optional>
#include <set>
#include <thread>
#include <tuple>
#include <vector>
#include <sqlite3.h>
#include <zipios++/zipfile.h>

#include "App/Actor.h"
#include "App/Application.h"
#include "Base/Interpreter.h"
#include <filesystem>
#ifdef _WIN32
#include <process.h>
#else
#include <unistd.h>
#endif

#include "App/PropertyPythonObject.h"
#include "App/PropertyExpressionEngine.h"
#include "App/ObjectIdentifier.h"
#include "App/AutoTransaction.h"
#include "App/WriteScope.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/DocumentParams.h"
#include "App/Expression.h"
#include "App/FeatureTest.h"
#include "App/FileBlobManager.h"
#include "App/Extension.h"
#include "App/FileHistory.h"
#include "App/GroupExtension.h"
#include "App/Link.h"
#include "App/Origin.h"
#include "App/OriginGroupExtension.h"
#include "App/Part.h"
#include "App/StringHasher.h"
#include "App/PropertyFile.h"
#include "App/PropertyHistory.h"
#include "App/SaveTrigger.h"
#include "App/TransactionLog.h"
#include "App/TransactionValue.h"
#include "App/Transactions.h"
#include "Base/Console.h"
#include "Base/FileInfo.h"
#include "Base/Stream.h"
#include <src/App/InitApplication.h>

// A stand-in for a view provider (docs/TransactionLogJournal.md sec 24.9): a
// transactional container that is not a document object, belongs to one,
// and reports its changes to that object's document.
class TxnLogFakeView: public App::TransactionalObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TxnLogFakeView);

public:
    TxnLogFakeView()
    {
        ADD_PROPERTY(Shade, (0));
        ADD_PROPERTY_TYPE(Paint, (0), "", App::Prop_OwnerValue, "");
    }
    App::PropertyInteger Shade;
    /// Part of what the owner holds, as the look of each element an object
    /// names is (App::Prop_OwnerValue)
    App::PropertyInteger Paint;
    App::DocumentObject* owner {nullptr};
    const App::DocumentObject* getTransactionOwner() const override
    {
        return owner;
    }
    bool isAttachedToDocument() const override
    {
        return owner && owner->isAttachedToDocument();
    }
    void onBeforeChange(const App::Property* prop) override
    {
        if (owner && owner->getDocument())
            onBeforeChangeProperty(owner->getDocument(), prop);
        App::TransactionalObject::onBeforeChange(prop);
    }
};

PROPERTY_SOURCE(TxnLogFakeView, App::TransactionalObject)

namespace {

class TransactionLogTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        if (TxnLogFakeView::getClassTypeId().isBad()) {
            TxnLogFakeView::init();
            // What the Gui does for its view providers: a record type.
            static App::TransactionProducer<App::TransactionObject> producer(
                TxnLogFakeView::getClassTypeId());
        }
    }

    void SetUp() override
    {
        _mode = App::DocumentParams::getTransactionLog();
        App::DocumentParams::setTransactionLog(1);
        // A row and an undo step per commit, which these cases count: the
        // folding of rapid commits (sec 37.4 P4) is its own case's.
        _coalesce = App::DocumentParams::getTransactionLogCoalesceSeconds();
        App::DocumentParams::setTransactionLogCoalesceSeconds(0);
        _docName = App::GetApplication().getUniqueDocumentName("txnlog");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _doc->setUndoMode(1);
        // The case's files in a folder of its own: ctest runs the cases as
        // processes side by side, and in the shared temporary folder a fixed
        // name -- and the backups a save of it prunes -- was every case's.
        // One case's TearDown removed the txnlog-*.FCBak another was about to
        // prune, and that save, complete, reported "error while managing
        // backup history" (aFileWithNoHistoryIsImportedAsOneRow, the mini,
        // 2026-11-30).
        static int cases = 0;
#ifdef _WIN32
        const int pid = _getpid();
#else
        const int pid = getpid();
#endif
        _tmp = Base::FileInfo::getTempPath() + "txnlog-case-" + std::to_string(pid) + "-"
            + std::to_string(++cases) + "/";
        std::error_code made;
        std::filesystem::remove_all(std::filesystem::u8path(_tmp), made);
        std::filesystem::create_directories(std::filesystem::u8path(_tmp), made);
        ASSERT_FALSE(made) << _tmp << ": " << made.message();
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_docName.c_str());
        App::DocumentParams::setTransactionLog(_mode);
        App::DocumentParams::setTransactionLogCoalesceSeconds(_coalesce);
        // What a case handed over (removeAtEnd()), now that nothing holds it
        for (const auto& path : _removeAtEnd) {
            std::error_code gone;
            const auto where = std::filesystem::u8path(path);
            std::filesystem::remove_all(where, gone);
            // Something still holding it is a finding, not a leftover to
            // shrug at: on Windows txnlog-crashed-wal stayed after
            // aRecoveryThatCannotTakeTheWalLeavesTheLogWhole (g1pro,
            // 2026-11-29) -- said with what is left, for the next run to
            // name what holds it
            if (std::filesystem::exists(where)) {
                std::string left;
                std::error_code walk;
                for (auto it = std::filesystem::recursive_directory_iterator(where, walk);
                     !walk && it != std::filesystem::recursive_directory_iterator();
                     it.increment(walk)) {
                    left += " " + it->path().lexically_relative(where).generic_string();
                }
                std::cerr << "TransactionLogTest: " << path << " not removed ("
                          << gone.message() << "); left:" << left << "\n";
            }
        }
        // A case that saves over a file it saved before leaves the old one as
        // a backup beside it, <name>.<stamp>.FCBak, in the case's folder: the
        // folder goes whole, and with it only this case's files (the temp
        // census, 2026-11-28). The saves keep their backups as a user's do --
        // turning them off is not this fixture's to do.
        if (!_tmp.empty()) {
            std::error_code gone;
            const auto where = std::filesystem::u8path(_tmp);
            std::filesystem::remove_all(where, gone);
            if (std::filesystem::exists(where)) {
                std::cerr << "TransactionLogTest: " << _tmp << " not removed (" << gone.message()
                          << ")\n";
            }
        }
    }

    /// The case's own temporary folder, ending in a separator: the place for
    /// the files it saves (see SetUp)
    const std::string& tmp() const
    {
        return _tmp;
    }

    App::Document* doc() { return _doc; }
    App::TransactionLog& log()
    {
        auto l = _doc->getTransactionLog();
        EXPECT_TRUE(l);
        return *l;
    }

    App::FeatureTest* make(const char* name)
    {
        return static_cast<App::FeatureTest*>(_doc->addObject("App::FeatureTest", name));
    }

    /// Head state of every (cid, prop) as the log tells it: the latest
    /// resolved ref, in op order; create/remove tracked as presence.
    struct Head
    {
        std::map<long, std::pair<std::string, std::string>> objects;  // id -> name, type
        std::map<std::pair<long, std::string>, std::string> values;
    };

    Head replayHead()
    {
        Head h;
        auto& store = log().store();
        for (auto& t : store.transactions()) {
            for (auto& o : store.ops(t.seq)) {
                if (o.op == "create") {
                    h.objects[o.cid] = {o.cname, o.ctype};
                }
                else if (o.op == "remove") {
                    h.objects.erase(o.cid);
                    for (auto it = h.values.begin(); it != h.values.end();) {
                        if (it->first.first == o.cid)
                            it = h.values.erase(it);
                        else
                            ++it;
                    }
                }
                else if (o.op == "set") {
                    if (!o.vafter.empty())
                        h.values[{o.cid, o.prop}] = o.vafter;
                    else if (!o.vbefore.empty() && h.values.count({o.cid, o.prop}) == 0)
                        h.values[{o.cid, o.prop}] = "";  // pending, unknown yet
                }
                else if (o.op == "delprop") {
                    h.values.erase({o.cid, o.prop});
                }
            }
        }
        return h;
    }

    /// A file the case saved, removed by TearDown once the fixture's document
    /// is closed and the case's own readers are gone: the case removing it
    /// itself held it open still -- the document saved there, a ZipFile read
    /// from it -- which Windows refuses ("Permission denied", g1pro,
    /// 2026-11-29: txnlog-open, -composed and -save left).
    void removeAtEnd(const std::string& path)
    {
        _removeAtEnd.push_back(path);
    }

    /// Close the fixture's document and give it a fresh one, for a case that
    /// needs the document gone in the middle.
    void closeAndRenew()
    {
        App::GetApplication().closeDocument(_docName.c_str());
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _doc->setUndoMode(1);
    }

    std::string _docName;
    App::Document* _doc {};

private:
    long _mode {0};
    long _coalesce {0};
    std::vector<std::string> _removeAtEnd;
    std::string _tmp;
};

TEST_F(TransactionLogTest, createSetRemoveAreLogged)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();

    doc()->openTransaction("set");
    obj->Integer.setValue(42);
    doc()->commitTransaction();

    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_EQ(txns.size(), 2u);
    EXPECT_EQ(txns[0].name, "create");
    EXPECT_EQ(txns[1].name, "set");
    EXPECT_EQ(txns[1].parent, txns[0].seq);

    auto ops = store.ops(txns[0].seq);
    ASSERT_FALSE(ops.empty());
    EXPECT_EQ(ops[0].op, "create");
    EXPECT_EQ(ops[0].cname, "Obj");
    EXPECT_EQ(ops[0].ctype, "App::FeatureTest");
    // One set per persisted property follows the create, its value written
    // with the commit (sec 25.4: nothing is left pending).
    size_t sets = 0;
    for (auto& o : ops) {
        if (o.op == "set") {
            ++sets;
            EXPECT_TRUE(o.vbefore.empty());
            EXPECT_EQ(o.vafter.size(), 40u) << o.prop;
        }
    }
    EXPECT_GT(sets, 5u);

    // The set: before is the copy the undo system took, after written.
    ops = store.ops(txns[1].seq);
    ASSERT_EQ(ops.size(), 1u);
    EXPECT_EQ(ops[0].op, "set");
    EXPECT_EQ(ops[0].prop, "Integer");
    EXPECT_EQ(ops[0].vbefore.size(), 40u);
    EXPECT_EQ(ops[0].vafter.size(), 40u);
    EXPECT_FALSE(ops[0].derived);
    // ... and that before is the create's after on Integer.
    for (auto& o : store.ops(txns[0].seq)) {
        if (o.op == "set" && o.prop == "Integer")
            EXPECT_EQ(o.vafter, ops[0].vbefore);
    }

    App::CapturedValue v;
    ASSERT_TRUE(log().readValue(store.ops(txns[1].seq)[0].vbefore, v));
    EXPECT_NE(v.fragment.find("Integer"), std::string::npos);
    EXPECT_NE(v.fragment.find("4711"), std::string::npos);

    doc()->openTransaction("remove");
    doc()->removeObject("Obj");
    doc()->commitTransaction();
    txns = store.transactions();
    ASSERT_EQ(txns.size(), 3u);
    ops = store.ops(txns[2].seq);
    EXPECT_EQ(ops.back().op, "remove");
    // The remove's befores resolved the set's pending after.
    EXPECT_EQ(store.ops(txns[1].seq)[0].vafter.size(), 40u);
    EXPECT_EQ(log().pendingCount(), 0u);
}

TEST_F(TransactionLogTest, unchangedWriteIsNotLogged)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    log().resolvePending();

    doc()->openTransaction("noop");
    obj->Integer.setValue(obj->Integer.getValue());
    doc()->commitTransaction();
    EXPECT_EQ(log().store().transactions().size(), 1u);
}

// sec 37.7 item 1: a dynamic property removed and one of the same name and
// type added in one transaction may get the removed one's freed address; the
// row says the removal all the same.
TEST_F(TransactionLogTest, aPropertyAddedInARemovedOnesPlaceIsNotItsSet)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    auto old = obj->addDynamicProperty("App::PropertyString", "Note", "Extra");
    static_cast<App::PropertyString*>(old)->setValue("first");
    doc()->commitTransaction();
    log().resolvePending();

    doc()->openTransaction("again");
    obj->removeDynamicProperty("Note");
    obj->Integer.setValue(1);   // the cleaner frees the removed one
    auto added = obj->addDynamicProperty("App::PropertyString", "Note", "Extra");
    static_cast<App::PropertyString*>(added)->setValue("second");
    doc()->commitTransaction();
    if (added != old)
        GTEST_SKIP() << "the allocator did not reuse the address";

    auto txns = log().store().transactions();
    ASSERT_EQ(txns.size(), 2u);
    int delprops = 0, addprops = 0, sets = 0;
    for (auto& o : log().store().ops(txns[1].seq)) {
        if (o.prop != "Note")
            continue;
        delprops += o.op == "delprop";
        addprops += o.op == "addprop";
        sets += o.op == "set";
    }
    EXPECT_EQ(delprops, 1);
    EXPECT_EQ(addprops, 1);
    EXPECT_EQ(sets, 1);
}

// sec 37.7 item 4: an undo inside a command commits its transaction while the
// application still names it; the command's next write must not throw.
TEST_F(TransactionLogTest, aWriteAfterAnUndoInsideACommandIsAStepOfItsOwn)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    {
        App::AutoTransaction command("Command");
        obj->Integer.setValue(1);
        EXPECT_FALSE(doc()->undoLogged(int64_t(999999)));   // no such row: refused
        EXPECT_NO_THROW(obj->Integer.setValue(2));
    }
    App::GetApplication().closeActiveTransaction();
    if (doc()->hasPendingTransaction())
        doc()->commitTransaction();
    EXPECT_EQ(obj->Integer.getValue(), 2);
}

// sec 37.9: a paste answered before it is imported. An object left out keeps
// the live one of its UID, and what was brought refers to it; a part
// assigned keeps its live origin, which its own origin and axes stand for.
TEST_F(TransactionLogTest, aPasteAnsweredAheadKeepsWhatIsLeftOutAndTheOrigin)
{
    doc()->openTransaction("make");
    auto obj = make("Obj");
    auto part = doc()->addObject("App::Part", "Part");
    doc()->commitTransaction();
    auto origin = part->getExtensionByType<App::OriginGroupExtension>()->getOrigin();
    ASSERT_TRUE(origin);
    origin->getX();   // its axes and planes made (they are lazy)
    const std::string originName = origin->getNameInDocument();
    const auto objects = doc()->getObjects().size();
    const int before = obj->Integer.getValue();

    auto other = App::GetApplication().newDocument("PasteAway", "PasteAway");
    const std::string otherName = other->getName();
    auto away = other->copyObject({obj});
    ASSERT_EQ(away.size(), 1u);
    static_cast<App::FeatureTest*>(away[0])->Integer.setValue(before + 3);
    auto link = static_cast<App::Link*>(other->addObject("App::Link", "L"));
    link->setLink(-1, away[0]);
    auto parts = other->copyObject({part}, true, true);
    App::DocumentObject* awayPart = nullptr;
    for (auto o : parts) {
        if (o->isDerivedFrom<App::Part>())
            awayPart = o;
    }
    ASSERT_TRUE(awayPart);
    static_cast<App::Part*>(awayPart)->Placement.setValue(
        Base::Placement(Base::Vector3d(7, 0, 0), Base::Rotation()));

    {
        App::Document::ImportClashScope scope(App::Document::ImportClashScope::Answered);
        scope.answers[away[0]->getNameInDocument()] = App::Document::ImportTake::Exclude;
        scope.answers[awayPart->getNameInDocument()] = App::Document::ImportTake::Assign;
        doc()->openTransaction("paste");
        doc()->copyObject({away[0], link, awayPart}, true);
        doc()->commitTransaction();
    }
    // Left out: ours as it was, the link brought links it
    EXPECT_EQ(obj->Integer.getValue(), before);
    App::Link* pasted = nullptr;
    for (auto o : doc()->getObjects()) {
        if (o->isDerivedFrom<App::Link>())
            pasted = static_cast<App::Link*>(o);
    }
    ASSERT_TRUE(pasted);
    EXPECT_EQ(pasted->getLinkedObjectValue(), obj);
    // Assigned: the part took the placement, and kept its origin
    EXPECT_DOUBLE_EQ(static_cast<App::Part*>(part)->Placement.getValue().getPosition().x, 7);
    EXPECT_EQ(std::string(part->getExtensionByType<App::OriginGroupExtension>()
                              ->getOrigin()->getNameInDocument()),
              originName);
    int origins = 0;
    for (auto o : doc()->getObjects())
        origins += o->isDerivedFrom<App::Origin>() ? 1 : 0;
    EXPECT_EQ(origins, 1);
    EXPECT_EQ(doc()->getObjects().size(), objects + 1);   // the link alone
    App::GetApplication().closeDocument(otherName.c_str());
}

TEST_F(TransactionLogTest, aGroupsElementPastedFollowsItsUidNotItsPlace)
{
    // Sec 37.12: their group [A, B] assigned onto ours, where A was removed
    // since; their A is no stand-in for our B, which took A's place
    doc()->openTransaction("make");
    auto a = make("A");
    auto b = make("B");
    auto group = static_cast<App::LinkGroup*>(doc()->addObject("App::LinkGroup", "G"));
    group->LinkMode.setValue(App::LinkBaseExtension::LinkModeAutoDelete);
    group->ElementList.setValues({a, b});
    doc()->commitTransaction();
    const int before = b->Integer.getValue();

    auto other = App::GetApplication().newDocument("PasteGroup", "PasteGroup");
    const std::string otherName = other->getName();
    auto away = other->copyObject({a, b, group});
    ASSERT_EQ(away.size(), 3u);
    auto awayA = away[0], awayB = away[1], awayGroup = away[2];
    ASSERT_EQ(static_cast<App::LinkGroup*>(awayGroup)->ElementList.getValues(),
              (std::vector<App::DocumentObject*>{awayA, awayB}));
    static_cast<App::FeatureTest*>(awayA)->Integer.setValue(42);
    static_cast<App::FeatureTest*>(awayB)->Integer.setValue(before + 5);

    doc()->openTransaction("remove A");
    doc()->removeObject(a->getNameInDocument());
    doc()->commitTransaction();
    ASSERT_EQ(group->ElementList.getValues(), std::vector<App::DocumentObject*>{b});

    {
        App::Document::ImportClashScope scope(App::Document::ImportClashScope::Answered);
        scope.answers[awayGroup->getNameInDocument()] = App::Document::ImportTake::Assign;
        doc()->openTransaction("paste");
        doc()->copyObject({awayGroup, awayA, awayB}, true);
        doc()->commitTransaction();
    }
    // Ours took their B's state, by its UID, and not their A's
    EXPECT_EQ(b->Integer.getValue(), before + 5);
    // Their A came as an object of its own, in the group beside our B
    const auto& elements = group->ElementList.getValues();
    ASSERT_EQ(elements.size(), 2u);
    EXPECT_NE(std::find(elements.begin(), elements.end(), b), elements.end());
    int tests = 0;
    for (auto o : doc()->getObjects())
        // dynamic_cast: FeatureTest is not exported, so its type id does not
        // link on Windows
        tests += dynamic_cast<App::FeatureTest*>(o) ? 1 : 0;
    EXPECT_EQ(tests, 2);
    App::GetApplication().closeDocument(otherName.c_str());
}

TEST_F(TransactionLogTest, replaysToIdenticalDocument)
{
    doc()->openTransaction("create");
    auto a = make("A");
    auto b = make("B");
    doc()->commitTransaction();

    doc()->openTransaction("edit");
    a->Integer.setValue(7);
    a->Float.setValue(2.5);
    a->String.setValue("seven");
    a->Vector.setValue(Base::Vector3d(1, 2, 3));
    b->IntegerList.setValues({1, 2, 3});
    doc()->commitTransaction();

    doc()->openTransaction("edit again");
    a->Integer.setValue(8);
    b->Link.setValue(a);
    doc()->commitTransaction();

    doc()->openTransaction("dynamic");
    auto dyn = a->addDynamicProperty("App::PropertyString", "Extra", "Base", "doc");
    ASSERT_TRUE(dyn);
    static_cast<App::PropertyString*>(dyn)->setValue("extra");
    doc()->commitTransaction();

    doc()->openTransaction("drop B");
    doc()->removeObject("B");
    doc()->commitTransaction();

    log().resolvePending();
    EXPECT_EQ(log().pendingCount(), 0u);

    Head head = replayHead();
    ASSERT_EQ(head.objects.size(), 1u);
    EXPECT_EQ(head.objects.begin()->second.first, "A");

    // Rebuild A from the head refs into a fresh document and compare
    // every property's bytes with the live one.
    std::string name2 = App::GetApplication().getUniqueDocumentName("replay");
    auto doc2 = App::GetApplication().newDocument(name2.c_str(), "testUser");
    auto a2 = static_cast<App::FeatureTest*>(doc2->addObject(
        head.objects.begin()->second.second.c_str(), "A"));
    ASSERT_TRUE(a2);
    size_t restored = 0;
    for (auto& kv : head.values) {
        ASSERT_FALSE(kv.second.empty()) << kv.first.second;
        App::Property* prop = a2->getPropertyByName(kv.first.second.c_str());
        if (!prop) {
            // The dynamic one: recreate it from the addprop op's type.
            prop = a2->addDynamicProperty("App::PropertyString", kv.first.second.c_str());
        }
        ASSERT_TRUE(prop) << kv.first.second;
        App::CapturedValue v;
        ASSERT_TRUE(log().readValue(kv.second, v)) << kv.first.second;
        App::restoreValue(*prop, v);
        ++restored;
    }
    EXPECT_GT(restored, 5u);

    std::map<std::string, App::Property*> live, copy;
    a->getPropertyMap(live);
    a2->getPropertyMap(copy);
    for (auto& kv : live) {
        short t = a->getPropertyType(kv.second);
        if ((t & App::Prop_Transient) || (t & App::Prop_NoPersist))
            continue;
        auto it = copy.find(kv.first);
        ASSERT_NE(it, copy.end()) << kv.first;
        if (kv.first == "Link" || kv.first == "Source1" || kv.first == "Source2")
            continue;  // cross-document links do not compare by bytes
        App::CapturedValue x = App::captureValue(*doc(), *kv.second);
        App::CapturedValue y = App::captureValue(*doc2, *it->second);
        EXPECT_EQ(x.fragment, y.fragment) << kv.first;
    }
    EXPECT_EQ(a2->Integer.getValue(), 8);
    EXPECT_EQ(a2->String.getValue(), std::string("seven"));
    EXPECT_EQ(static_cast<App::PropertyString*>(a2->getPropertyByName("Extra"))->getValue(),
              std::string("extra"));
    App::GetApplication().closeDocument(name2.c_str());
}

TEST_F(TransactionLogTest, implicitTransactionsGroupByInvocation)
{
    // Undo off: nothing is kept for undo, but the log still records.
    doc()->setUndoMode(0);
    auto obj = make("Obj");
    ASSERT_TRUE(obj);
    // The create opened an implicit transaction of its own (no scope is
    // active here); close it so the scope below is its own transaction.
    EXPECT_TRUE(doc()->hasPendingTransaction());
    doc()->commitTransaction();
    {
        App::Application::InvocationScope scope("test");
        obj->Integer.setValue(1);
        obj->Float.setValue(2.0);
        // Still open: the invocation has not returned.
        EXPECT_TRUE(doc()->hasPendingTransaction());
    }
    EXPECT_FALSE(doc()->hasPendingTransaction());
    EXPECT_EQ(doc()->getAvailableUndoNames().size(), 0u);

    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 2u);   // the create (outside any scope), the scope
    const auto& last = txns.back();
    EXPECT_EQ(last.kind, "implicit");
    EXPECT_EQ(last.origin, "test");
    EXPECT_NE(last.name.find("test"), std::string::npos);
    size_t sets = 0;
    for (auto& o : store.ops(last.seq)) {
        if (o.op == "set") {
            ++sets;
            EXPECT_TRUE(o.prop == "Integer" || o.prop == "Float") << o.prop;
            EXPECT_EQ(o.vbefore.size(), 40u);
        }
    }
    EXPECT_EQ(sets, 2u);

    // An explicit transaction closes an implicit one first.
    obj->Integer.setValue(5);
    EXPECT_TRUE(doc()->hasPendingTransaction());
    doc()->openTransaction("explicit");
    obj->Integer.setValue(6);
    doc()->commitTransaction();
    txns = store.transactions();
    ASSERT_GE(txns.size(), 4u);
    EXPECT_EQ(txns[txns.size() - 2].kind, "implicit");
    EXPECT_EQ(txns.back().kind, "user");
    EXPECT_EQ(txns.back().name, "explicit");

    // Undo on: the implicit transaction is recorded, and is no undo step of
    // its own (docs/TransactionLogJournal.md sec 33.4). With no step of the user's
    // below it there is nothing to undo ...
    doc()->setUndoMode(1);
    {
        App::Application::InvocationScope scope("again");
        obj->Integer.setValue(9);
    }
    EXPECT_EQ(store.transactions().back().kind, "implicit");
    EXPECT_TRUE(doc()->getAvailableUndoNames().empty());
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
    EXPECT_FALSE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 9);
    // ... and it goes with the user's step it follows: one undo takes both,
    // one redo puts both back.
    doc()->openTransaction("user");
    obj->Integer.setValue(10);
    doc()->commitTransaction();
    {
        App::Application::InvocationScope scope("after");
        obj->Integer.setValue(11);
    }
    EXPECT_EQ(doc()->getAvailableUndoNames(), std::vector<std::string> {"user"});
    const size_t before = store.transactions().size();
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 9);
    EXPECT_TRUE(doc()->getAvailableUndoNames().empty());
    EXPECT_EQ(doc()->getAvailableRedoNames(), std::vector<std::string> {"user"});
    EXPECT_EQ(store.transactions().size(), before + 2);   // a row for each step taken
    // An implicit step ends no redo step.
    {
        App::Application::InvocationScope scope("meanwhile");
        obj->Float.setValue(3.0);
    }
    EXPECT_EQ(doc()->getAvailableRedoNames(), std::vector<std::string> {"user"});
    EXPECT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 11);
    EXPECT_EQ(obj->Float.getValue(), 3.0);
    EXPECT_TRUE(doc()->getAvailableRedoNames().empty());
}

TEST_F(TransactionLogTest, recomputeRecordAndSession)
{
    auto& store = log().store();
    auto sessions = store.sessions();
    ASSERT_EQ(sessions.size(), 1u);
    EXPECT_EQ(sessions[0].id, log().session());
    EXPECT_EQ(sessions[0].env, log().environment());
    EXPECT_EQ(sessions[0].closed, 0.0);
    // Identity is off by default: nothing personal in the row -- the
    // desktop user is `host` (sec 30.4 P3), the machine not named.
    auto users = store.users();
    ASSERT_EQ(users.size(), 1u);
    EXPECT_EQ(sessions[0].user, users[0].id);
    EXPECT_EQ(users[0].kind, "local");
    EXPECT_EQ(users[0].name, "host");
    EXPECT_TRUE(sessions[0].host.empty());
    EXPECT_TRUE(sessions[0].access.empty());
    EXPECT_NE(store.environmentJson(log().environment()).find("BuildVersionMajor"),
              std::string::npos);

    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    obj->Integer.setValue(3);
    doc()->recompute();

    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 2u);
    const auto& rec = txns.back();
    EXPECT_EQ(rec.kind, "recompute");
    EXPECT_EQ(rec.session, log().session());
    EXPECT_NE(rec.script.find("\"objects\":[{\"id\":" + std::to_string(obj->getID())),
              std::string::npos) << rec.script;
    // Sec 27.53: by id and time only -- the name is the file's name table's,
    // the environment the session's -- and only what was recomputed.
    EXPECT_EQ(rec.script.find("\"name\""), std::string::npos) << rec.script;
    EXPECT_EQ(rec.script.find("\"env\""), std::string::npos) << rec.script;
    EXPECT_NE(rec.script.find(",\"s\":"), std::string::npos) << rec.script;
    EXPECT_EQ(rec.script.find("error"), std::string::npos);
    auto other = make("Other");
    doc()->recompute();
    obj->Integer.setValue(4);
    doc()->recompute();
    // What was made up to date, not every object looked at: `Other` was
    // not touched.
    const auto second = store.transactions().back();
    ASSERT_EQ(second.kind, "recompute");
    EXPECT_NE(second.script.find("{\"id\":" + std::to_string(obj->getID()) + ","),
              std::string::npos) << second.script;
    EXPECT_EQ(second.script.find("{\"id\":" + std::to_string(other->getID()) + ","),
              std::string::npos) << second.script;
    // Nothing touched: no record at all.
    const auto count = store.transactions().size();
    doc()->recompute();
    EXPECT_EQ(store.transactions().size(), count);
    EXPECT_TRUE(store.ops(rec.seq).empty());
    // The implicit transaction holding the write comes before the record.
    EXPECT_EQ(txns[txns.size() - 2].kind, "implicit");
}

TEST_F(TransactionLogTest, touchedStateInTheRows)
{
    // Sec 27.58: a set records the touched state before it, and a recompute
    // record each object's before and, when not clean, after. Sec 27.59: a
    // recompute run inside a transaction is recorded after its row.
    using Obj = App::DocumentObject;
    auto& store = log().store();
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    obj->touch();
    doc()->recompute();
    ASSERT_EQ(obj->getLogTouchedBits(), 0);
    ASSERT_FALSE(obj->Integer.isTouched());

    doc()->openTransaction("edit");
    obj->Integer.setValue(5);
    const int atRecompute = obj->getLogTouchedBits();
    doc()->recompute();
    doc()->commitTransaction();
    EXPECT_EQ(obj->getLogTouchedBits(), 0);
    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 2u);
    const auto& rec = txns.back();
    const auto& edit = txns[txns.size() - 2];
    ASSERT_EQ(rec.kind, "recompute");
    EXPECT_EQ(edit.name, "edit");
    EXPECT_EQ(rec.parent, edit.seq);
    int integerBefore = -2;
    int derivedBefore = -2;
    for (const auto& o : store.ops(edit.seq)) {
        if (o.op == "set" && o.prop == "Integer")
            integerBefore = o.touched;
        if (o.op == "set" && o.derived)
            derivedBefore = o.touched;
    }
    EXPECT_EQ(integerBefore, 0);
    // A derived write's state is the record's.
    EXPECT_EQ(derivedBefore, -1);
    const std::string id = "{\"id\":" + std::to_string(obj->getID()) + ",";
    const auto at = rec.script.find(id);
    ASSERT_NE(at, std::string::npos) << rec.script;
    const std::string entry = rec.script.substr(at, rec.script.find('}', at) - at);
    EXPECT_NE(entry.find(",\"b\":" + std::to_string(atRecompute) + ",\"p\":[\"Integer\"]"),
              std::string::npos) << entry;
    EXPECT_EQ(entry.find("\"a\""), std::string::npos) << entry;

    // Two edits and no recompute: the second's before is the first's after.
    doc()->openTransaction("one");
    obj->Integer.setValue(6);
    doc()->commitTransaction();
    const int afterOne = obj->getLogTouchedBits();
    EXPECT_TRUE(afterOne & Obj::LogTouch);
    doc()->openTransaction("two");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    txns = store.transactions();
    ASSERT_EQ(txns.back().name, "two");
    int second = -2;
    for (const auto& o : store.ops(txns.back().seq)) {
        if (o.op == "set" && o.prop == "Integer")
            second = o.touched;
    }
    EXPECT_EQ(second, afterOne | Obj::LogPropTouched);

    // An aborted transaction takes its recompute record with it.
    const auto count = store.transactions().size();
    doc()->openTransaction("dropped");
    obj->Integer.setValue(8);
    doc()->recompute();
    doc()->abortTransaction();
    EXPECT_EQ(store.transactions().size(), count);
}

TEST_F(TransactionLogTest, undoAndRedoLeaveTheRowsTouchedState)
{
    // Sec 27.63: an undo leaves every object touched as it was before the
    // step -- recomputes after the step taken back too -- and a redo as it
    // was before the undo, hot or cold; not touched by every write the undo
    // made. And the undo's row records the state it left, which a restore
    // through the rows reads.
    using State = std::map<std::string, std::pair<int, std::vector<std::string>>>;
    auto state = [&]() {
        State s;
        for (auto obj : doc()->getObjects()) {
            std::vector<App::Property*> props;
            obj->getPropertyList(props);
            std::vector<std::string> touched;
            // The bit: a link's isTouched() is also its target's revision.
            for (auto p : props) {
                if (p->hasTouchedBit())
                    touched.emplace_back(p->getName());
            }
            std::sort(touched.begin(), touched.end());
            s[obj->getNameInDocument()] = {obj->getLogTouchedBits(), touched};
        }
        return s;
    };
    // What differs, for the failure message.
    auto diff = [](const State& got, const State& want) {
        std::ostringstream out;
        for (const auto& kv : want) {
            auto it = got.find(kv.first);
            if (it == got.end()) {
                out << " " << kv.first << " missing;";
                continue;
            }
            if (it->second.first != kv.second.first)
                out << " " << kv.first << " bits " << it->second.first << " want "
                    << kv.second.first << ";";
            for (const auto& p : it->second.second) {
                if (!std::count(kv.second.second.begin(), kv.second.second.end(), p))
                    out << " " << kv.first << "." << p << " touched;";
            }
            for (const auto& p : kv.second.second) {
                if (!std::count(it->second.second.begin(), it->second.second.end(), p))
                    out << " " << kv.first << "." << p << " clean;";
            }
        }
        for (const auto& kv : got) {
            if (!want.count(kv.first))
                out << " " << kv.first << " extra;";
        }
        return out.str();
    };
    for (int cold = 0; cold < 2; ++cold) {
        SCOPED_TRACE(cold ? "cold" : "hot");
        if (cold)
            closeAndRenew();
        doc()->setMaxUndoStackSize(cold ? 1 : 20);
        // Each operation: the undo count before and after it, and the
        // state before it.
        struct Before
        {
            int count;
            int after;
            State state;
        };
        std::vector<Before> before;
        auto op = [&](const std::function<void()>& fn) {
            before.push_back({doc()->getAvailableUndos(), 0, state()});
            fn();
            before.back().after = doc()->getAvailableUndos();
        };
        App::FeatureTest* a {};
        App::FeatureTest* b {};
        op([&]() {
            doc()->openTransaction("create");
            a = make("A");
            b = make("B");
            b->Link.setValue(a);
            doc()->commitTransaction();
        });
        op([&]() { doc()->recompute(); });
        op([&]() {
            doc()->openTransaction("one");
            a->Integer.setValue(1);
            doc()->commitTransaction();
        });
        op([&]() { doc()->recompute(); });
        op([&]() {
            doc()->openTransaction("two");
            a->Integer.setValue(2);
            doc()->commitTransaction();
        });
        op([&]() {
            doc()->openTransaction("three");
            b->Integer.setValue(3);
            doc()->recompute();
            doc()->commitTransaction();
        });
        op([&]() {
            doc()->openTransaction("four");
            a->Integer.setValue(4);
            doc()->commitTransaction();
        });
        const int steps = doc()->getAvailableUndos();
        ASSERT_GE(steps, 5);
        // The state the undo to `count` steps must leave: the one before the
        // operation that made step count + 1.
        auto expected = [&](int count) {
            for (const auto& o : before) {
                if (o.count == count && o.after > count)
                    return o.state;
            }
            ADD_FAILURE() << "no operation made step " << count + 1;
            return State();
        };
        std::vector<State> beforeUndo(steps + 1);
        for (int count = steps - 1; count >= 0; --count) {
            beforeUndo[count + 1] = state();
            ASSERT_TRUE(doc()->undo()) << count;
            EXPECT_EQ(diff(state(), expected(count)), "") << "undo to " << count;
        }
        for (int count = 1; count <= steps; ++count) {
            ASSERT_TRUE(doc()->redo()) << count;
            EXPECT_EQ(diff(state(), beforeUndo[count]), "") << "redo to " << count;
        }
        for (int count = steps - 1; count >= 0; --count) {
            ASSERT_TRUE(doc()->undo()) << count;
            EXPECT_EQ(diff(state(), expected(count)), "") << "undo again to " << count;
        }
        // Each undo's row carries the state it left.
        int recorded = 0;
        for (const auto& t : log().store().transactions()) {
            if ((t.kind == "undo" || t.kind == "redo")
                    && t.script.find("\"objects\"") != std::string::npos)
                ++recorded;
        }
        EXPECT_GE(recorded, 3 * (steps - 1));
    }
}

TEST_F(TransactionLogTest, writerOutlivesTransaction)
{
    // Undo off: the transaction is deleted at commit, and with it the
    // copies the writer serialises unless it holds a share of them (sec
    // 20.2, decision 4). Values are read back after the queue drains.
    doc()->setUndoMode(0);
    auto obj = make("Obj");
    doc()->commitTransaction();
    std::string big(200000, 'x');
    for (int i = 0; i < 20; ++i) {
        App::Application::InvocationScope scope("edit");
        obj->Integer.setValue(100 + i);
        obj->String.setValue(big + std::to_string(i));
    }
    EXPECT_FALSE(doc()->hasPendingTransaction());
    // Seq numbers are handed out ahead of the writes.
    EXPECT_EQ(log().lastSeq(), 21);

    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_EQ(txns.size(), 21u);
    // Every before value is there, and the copy was the value at the time:
    // the i-th edit's before on String is the (i-1)-th string.
    int seen = 0;
    for (size_t k = 2; k < txns.size(); ++k) {
        for (auto& o : store.ops(txns[k].seq)) {
            if (o.prop != "String")
                continue;
            ASSERT_EQ(o.vbefore.size(), 40u) << txns[k].seq;
            App::CapturedValue v;
            ASSERT_TRUE(log().readValue(o.vbefore, v));
            EXPECT_NE(v.fragment.find(big + std::to_string(k - 2)), std::string::npos) << k;
            ++seen;
        }
    }
    EXPECT_EQ(seen, 19);
    // The head after ref is pending until resolved; then it is the last.
    log().resolvePending();
    EXPECT_EQ(log().pendingCount(), 0u);
    auto ops = store.ops(txns.back().seq);
    for (auto& o : ops) {
        if (o.prop == "String") {
            App::CapturedValue v;
            ASSERT_TRUE(log().readValue(o.vafter, v));
            EXPECT_NE(v.fragment.find(big + "19"), std::string::npos);
        }
    }
}

TEST_F(TransactionLogTest, saveRecordAndVersion)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(11);
    doc()->commitTransaction();
    // The after values are written with the commit (sec 25.4).
    EXPECT_EQ(log().pendingCount(), 0u);

    const std::string path = tmp() + "txnlog-save.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));

    // A snapshot resolves what was pending first (sec 21).
    EXPECT_EQ(log().pendingCount(), 0u);

    // saveAs renames the transient directory, and the store moved with it.
    auto& store = log().store();
    EXPECT_EQ(log().path().find(doc()->TransientDir.getStrValue()), 0u) << log().path();
    auto versions = store.versions();
    ASSERT_EQ(versions.size(), 1u);
    const auto& v = versions[0];
    EXPECT_EQ(v.num, 1);
    EXPECT_EQ(v.kind, "unnamed");
    EXPECT_EQ(v.branch, 1);
    EXPECT_FALSE(v.uuid.empty());
    EXPECT_EQ(v.env, log().environment());
    EXPECT_GT(v.schema, 0);
    EXPECT_EQ(v.docxml_hash.size(), 40u);

    // The version's Document.xml is the file's Document.xml, byte for byte:
    // its hash is the hash of the archive entry, and the value holds it.
    zipios::ZipFile zip(path);
    std::unique_ptr<std::istream> entry(zip.getInputStream("Document.xml"));
    ASSERT_TRUE(entry);
    std::string fromFile((std::istreambuf_iterator<char>(*entry)), std::istreambuf_iterator<char>());
    EXPECT_FALSE(fromFile.empty());
    EXPECT_EQ(App::hashBytes(fromFile), v.docxml_hash);
    // The manifest names the entry's composite (sec 23.3), which reads
    // back as the file's bytes.
    auto manifest = store.manifest(v.num);
    ASSERT_GE(manifest.size(), 1u);
    EXPECT_EQ(manifest[0].entry, "Document.xml");
    App::CapturedValue stored;
    ASSERT_TRUE(log().readValue(manifest[0].hash, stored));
    EXPECT_EQ(stored.fragment, fromFile);

    // A file on disk is matched to its version by that hash.
    App::LogVersion found;
    ASSERT_TRUE(store.findVersion(v.docxml_hash, found));
    EXPECT_EQ(found.num, v.num);
    EXPECT_FALSE(store.findVersion(std::string(40, '0'), found));

    // The save row follows the version's sequence and names it.
    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 1u);
    const auto& save = txns.back();
    EXPECT_EQ(save.kind, "save");
    EXPECT_EQ(save.parent, v.seq);
    EXPECT_NE(save.script.find("\"version\":1"), std::string::npos) << save.script;
    EXPECT_NE(save.script.find(v.docxml_hash), std::string::npos);
    EXPECT_TRUE(store.ops(save.seq).empty());

    // Truncation keeps the value a manifest names.
    store.truncate(save.seq);
    EXPECT_TRUE(store.hasEntity(manifest[0].hash));

    removeAtEnd(path);
}

TEST_F(TransactionLogTest, historyInitialisedFromFile)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(11);
    doc()->commitTransaction();
    const std::string path = tmp() + "txnlog-open.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));

    zipios::ZipFile zip(path);
    std::unique_ptr<std::istream> entry(zip.getInputStream("Document.xml"));
    ASSERT_TRUE(entry);
    std::string fromFile((std::istreambuf_iterator<char>(*entry)), std::istreambuf_iterator<char>());
    ASSERT_FALSE(fromFile.empty());
    // openDocument() hands back a document already open at that path, so
    // the file is opened under another name.
    const std::string copy = tmp() + "txnlog-open-copy.TStd";
    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));

    // Both archive readers: the random-access one and the forward-only one
    // the tap has to be ended in front of (sec 16.6).
    const bool randomAccess = App::DocumentParams::getArchiveRandomAccess();
    for (bool mode : {true, false}) {
        App::DocumentParams::setArchiveRandomAccess(mode);
        App::Document* opened = App::GetApplication().openDocument(copy.c_str(), false);
        App::DocumentParams::setArchiveRandomAccess(randomAccess);
        ASSERT_TRUE(opened) << "random access " << mode;
        auto olog = opened->getTransactionLog();
        ASSERT_TRUE(olog);
        auto& store = olog->store();
        // The store followed the transient directory the restored Uid renamed.
        EXPECT_EQ(olog->path().find(opened->TransientDir.getStrValue()), 0u)
            << olog->path() << " not under " << opened->TransientDir.getValue();
        EXPECT_TRUE(Base::FileInfo(olog->path()).exists());

        // Version 1 is the file as found, and the restore record names it.
        auto versions = store.versions();
        ASSERT_EQ(versions.size(), 1u) << "random access " << mode;
        const auto& v = versions[0];
        EXPECT_EQ(v.num, 1);
        EXPECT_EQ(v.kind, "unnamed");
        EXPECT_EQ(v.seq, 0);
        EXPECT_GT(v.schema, 0);
        EXPECT_EQ(v.docxml_hash, App::hashBytes(fromFile)) << "random access " << mode;
        App::CapturedValue stored;
        ASSERT_TRUE(olog->readValue(v.docxml_hash, stored));
        EXPECT_EQ(stored.fragment, fromFile);
        auto manifest = store.manifest(v.num);
        ASSERT_GE(manifest.size(), 1u);
        EXPECT_EQ(manifest[0].entry, "Document.xml");

        auto txns = store.transactions();
        ASSERT_EQ(txns.size(), 1u);
        EXPECT_EQ(txns[0].kind, "restore");
        EXPECT_EQ(txns[0].parent, 0);
        EXPECT_NE(txns[0].script.find("\"version\":1"), std::string::npos) << txns[0].script;
        EXPECT_TRUE(store.ops(txns[0].seq).empty());
        EXPECT_EQ(olog->pendingCount(), 0u);

        // The ops start at the next transaction, after the restore row.
        opened->openTransaction("edit");
        static_cast<App::FeatureTest*>(opened->getObject("Obj"))->Integer.setValue(12);
        opened->commitTransaction();
        txns = store.transactions();
        ASSERT_EQ(txns.size(), 2u);
        EXPECT_EQ(txns[1].parent, txns[0].seq);
        EXPECT_FALSE(store.ops(txns[1].seq).empty());

        App::GetApplication().closeDocument(opened->getName());
    }

    removeAtEnd(path);
    removeAtEnd(copy);
}

// Register 1012: the record of an older format's open is put off while a step
// is open -- in the GUI the views' first writes open one -- and then follows
// that step's row. The file had no history, so no save vouches for the open,
// and it was taken for a file that is not its history's: no two states with
// the open between them could be compared, after any number of saves.
TEST_F(TransactionLogTest, anOpenPutOffBehindAStepIsNoJump)
{
    const std::string path = tmp() + "txnlog-putoff.FCStd";
    const std::string next = tmp() + "txnlog-putoff-next.TStd";
    App::DocumentParams::setTransactionLog(0);
    auto& app = App::GetApplication();
    App::Document* old = app.newDocument("putOffOld", "testUser");
    old->addObject("App::FeatureTest", "Obj");
    old->SaveSchemaVersion.setValue(4);
    ASSERT_TRUE(old->saveAs(path.c_str()));
    app.closeDocument(old->getName());
    App::DocumentParams::setTransactionLog(2);

    auto integer = [](App::Document* doc) -> App::PropertyInteger& {
        return static_cast<App::FeatureTest*>(doc->getObject("Obj"))->Integer;
    };
    fastsignals::scoped_connection writes =
        app.signalFinishRestoreDocument.connect([&](const App::Document& read) {
            auto doc = const_cast<App::Document*>(&read);
            doc->setUndoMode(1);
            doc->openTransaction("while it opens");
            integer(doc).setValue(7);
        });
    App::Document* opened = app.openDocument(path.c_str(), false);
    writes.disconnect();
    ASSERT_TRUE(opened);
    opened->commitTransaction();
    opened->openTransaction("edit");
    integer(opened).setValue(9);
    opened->commitTransaction();

    // The case: the open's record follows the step's.
    opened->getTransactionLog()->flush();
    const auto rows = opened->getTransactionLog()->store().transactions();
    ASSERT_EQ(rows.size(), 3u);
    EXPECT_EQ(rows[0].kind, "user");
    ASSERT_EQ(rows[1].kind, "restore");
    EXPECT_EQ(rows[1].parent, rows[0].seq);

    auto compared = [&](App::Document* doc) {
        std::string found = "nothing";
        try {
            for (const auto& c : doc->compareStates(rows[0].seq, rows[2].seq)) {
                if (c.prop == "Integer")
                    found = "Integer";
            }
        }
        catch (Base::Exception& e) {
            found = e.what();
        }
        return found;
    };
    EXPECT_EQ(compared(opened), "Integer");
    // Nor once the file has a history, and the open is an old one of it.
    for (int k = 0; k < 2; ++k) {
        ASSERT_TRUE(opened->saveAs(next.c_str()));
        app.closeDocument(opened->getName());
        opened = app.openDocument(next.c_str(), false);
        ASSERT_TRUE(opened);
        EXPECT_EQ(compared(opened), "Integer") << "open " << k;
    }
    app.closeDocument(opened->getName());
}

TEST_F(TransactionLogTest, snapshotAndCadence)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();

    // On demand: a version like a save's, with no file written, and a
    // `snapshot` record naming it. Nothing is pending (sec 25.4).
    EXPECT_EQ(log().pendingCount(), 0u);
    int64_t num = doc()->snapshotToLog();
    EXPECT_EQ(num, 1);
    EXPECT_EQ(log().pendingCount(), 0u);
    auto& store = log().store();
    auto versions = store.versions();
    ASSERT_EQ(versions.size(), 1u);
    EXPECT_EQ(versions[0].kind, "unnamed");
    auto manifest = store.manifest(1);
    ASSERT_GE(manifest.size(), 1u);
    EXPECT_EQ(manifest[0].entry, "Document.xml");
    App::CapturedValue xml;
    ASSERT_TRUE(log().readValue(manifest[0].hash, xml));
    EXPECT_NE(xml.fragment.find("Document SchemaVersion="), std::string::npos)
        << xml.fragment.substr(0, 400);
    EXPECT_NE(xml.fragment.find("Obj"), std::string::npos);
    auto txns = store.transactions();
    EXPECT_EQ(txns.back().kind, "snapshot");
    EXPECT_TRUE(Base::FileInfo(doc()->FileName.getValue()).fileName().empty());

    // The cadence: every N commits since the last version.
    const long every = App::DocumentParams::getTransactionLogSnapshotTransactions();
    App::DocumentParams::setTransactionLogSnapshotTransactions(3);
    for (int i = 0; i < 7; ++i) {
        doc()->openTransaction("edit");
        obj->Integer.setValue(10 + i);
        doc()->commitTransaction();
    }
    App::DocumentParams::setTransactionLogSnapshotTransactions(every);
    // 7 commits after the on-demand version: versions at the 3rd and 6th.
    EXPECT_EQ(store.versions().size(), 3u);
    // A snapshot is never taken inside an open transaction.
    App::DocumentParams::setTransactionLogSnapshotTransactions(1);
    doc()->openTransaction("open");
    obj->Integer.setValue(99);
    EXPECT_EQ(doc()->snapshotToLog(), 0);
    doc()->commitTransaction();
    App::DocumentParams::setTransactionLogSnapshotTransactions(every);
    EXPECT_EQ(store.versions().size(), 4u);
}

TEST_F(TransactionLogTest, evictsUnnamedVersions)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();

    const long keep = App::DocumentParams::getTransactionLogKeepVersions();
    App::DocumentParams::setTransactionLogKeepVersions(2);
    std::vector<std::string> docxml;
    for (int i = 0; i < 4; ++i) {
        doc()->openTransaction("edit");
        obj->Integer.setValue(i);
        doc()->commitTransaction();
        ASSERT_EQ(doc()->snapshotToLog(), i + 1);
        App::LogVersion v;
        ASSERT_TRUE(log().store().getVersion(i + 1, v));
        docxml.push_back(v.docxml_hash);
    }
    App::DocumentParams::setTransactionLogKeepVersions(keep);

    // A named version is never evicted (sec 16.3).
    App::DocumentParams::setTransactionLogKeepVersions(1);
    ASSERT_TRUE(log().store().nameVersion(3, "release"));
    EXPECT_FALSE(log().store().nameVersion(99, "x"));
    doc()->openTransaction("edit");
    obj->Integer.setValue(42);
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 5);
    App::DocumentParams::setTransactionLogKeepVersions(keep);
    {
        auto vs = log().store().versions();
        ASSERT_EQ(vs.size(), 2u);
        EXPECT_EQ(vs[0].num, 3);
        EXPECT_EQ(vs[0].kind, "named");
        EXPECT_EQ(vs[0].name, "release");
        EXPECT_EQ(vs[1].num, 5);
        ASSERT_TRUE(log().store().nameVersion(3, ""));
        EXPECT_EQ(log().store().versions()[0].kind, "unnamed");
    }
    // Back to the state the first checks below expect.
    ASSERT_TRUE(log().store().nameVersion(3, "release"));

    // The two newest unnamed versions remain; the evicted ones took their
    // Document.xml values with them, the survivors kept theirs.
    auto& store = log().store();
    auto versions = store.versions();
    ASSERT_EQ(versions.size(), 2u);
    EXPECT_EQ(versions[0].num, 3);
    EXPECT_EQ(versions[1].num, 5);
    EXPECT_TRUE(store.manifest(1).empty());
    EXPECT_TRUE(store.manifest(4).empty());
    // What only they held is collected for several of them together, later
    // (register 1103); the store says that some waits
    EXPECT_TRUE(store.uncollected());
    ASSERT_TRUE(store.collect());
    EXPECT_FALSE(store.uncollected());
    EXPECT_FALSE(store.hasEntity(docxml[0]));
    EXPECT_FALSE(store.hasEntity(docxml[1]));
    EXPECT_TRUE(store.hasEntity(docxml[2]));
    // Version 3's Document.xml was superseded by 4's and is a patch toward
    // it (sec 23.2), so 4's stays as the anchor 3 decodes through -- an
    // orphan the collector holds for as long as the delta needs it (23.5).
    App::LogEntity named;
    ASSERT_TRUE(store.getEntity(docxml[2], named));
    if (named.enc == "delta") {
        EXPECT_EQ(named.base, docxml[3]);
        EXPECT_TRUE(store.hasEntity(docxml[3]));
    }
    else {
        EXPECT_FALSE(store.hasEntity(docxml[3]));
    }
    // Ops are never evicted, nor their values: the edits' before refs read.
    for (auto& t : store.transactions()) {
        for (auto& o : store.ops(t.seq)) {
            if (!o.vbefore.empty())
                EXPECT_TRUE(store.hasEntity(o.vbefore)) << t.seq;
        }
    }
    EXPECT_GE(store.transactions().size(), 9u);
}

// Sec 23.2, 37.4 P7: a named version is a full anchor. Naming one makes
// what it reaches full again -- its entries, their skeletons and parts --
// and the versions and edits after it leave those full.
// Register 1103. Each version past TransactionLogKeepVersions evicts the
// oldest, and each eviction read the whole graph of what the store holds to
// free what that one version let go. A recompute handed to a worker takes a
// version, so that was one read of everything the session had written with
// every edit, on the log's thread, which the hand-over waits for: 0.1 s at
// the first edit of 200 boxes, 2.2 s at the fortieth, and no end to it. The
// count, not the clock: 40 versions one after another, each flushed as a
// hand-over flushes it.
TEST_F(TransactionLogTest, versionsEvictedOneAfterAnotherDoNotReadTheStoreEachTime)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();

    const long keep = App::DocumentParams::getTransactionLogKeepVersions();
    App::DocumentParams::setTransactionLogKeepVersions(5);
    log().flush();
    App::TransactionStore::graphWalks(true);
    for (int i = 0; i < 40; ++i) {
        doc()->openTransaction("edit");
        obj->Integer.setValue(i);
        doc()->commitTransaction();
        ASSERT_EQ(doc()->snapshotToLog(), i + 1);
        log().flush();
    }
    const auto walks = App::TransactionStore::graphWalks();
    App::DocumentParams::setTransactionLogKeepVersions(keep);
    // 35 of them evict; the leavings of sixteen are collected together
    EXPECT_LE(walks, 3) << "the whole store read " << walks << " times for 40 versions";

    // Whatever is still to be collected, the versions are gone at once: five
    // are listed, and one evicted is not got again
    auto& store = log().store();
    const auto versions = store.versions();
    ASSERT_EQ(versions.size(), 5u);
    EXPECT_EQ(versions.front().num, 36);
    EXPECT_EQ(versions.back().num, 40);
    App::LogVersion gone;
    EXPECT_FALSE(store.getVersion(35, gone));
    EXPECT_TRUE(store.manifest(35).empty());
}

namespace
{
/// TransactionLogKeepVersions for the length of a case
struct KeepVersions
{
    explicit KeepVersions(long keep)
        : before(App::DocumentParams::getTransactionLogKeepVersions())
    {
        App::DocumentParams::setTransactionLogKeepVersions(keep);
    }
    ~KeepVersions()
    {
        App::DocumentParams::setTransactionLogKeepVersions(before);
    }
    long before;
};

/// An edit of `obj` and a version after it, as a hand-over to a worker takes
void editAndVersion(App::Document* doc, App::FeatureTest* obj, int value)
{
    doc->openTransaction("edit");
    obj->Integer.setValue(value);
    doc->commitTransaction();
    ASSERT_GT(doc->snapshotToLog(), 0);
}

/// Waits for a collection to go through with no flush: one would have it
/// give way
bool collectedByItself(int64_t atLeast = 1)
{
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(30);
    while (App::TransactionStore::collections() < atLeast) {
        if (std::chrono::steady_clock::now() > end)
            return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    return true;
}
}  // namespace

// Register 1103. The leavings of evicted versions are collected by a job on
// the log's thread. A flush that comes meanwhile -- a hand-over, a read of
// the log -- does not wait for it: the collection gives way, nothing is
// changed, and it is made later, in a quiet moment.
TEST_F(TransactionLogTest, aFlushDoesNotWaitForTheCollectionOfWhatVersionsLeft)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(5);
    // five kept, sixteen dropped: as many as are collected together
    for (int i = 0; i < 21; ++i) {
        editAndVersion(doc(), obj, i);
        log().flush();
    }
    ASSERT_TRUE(log().store().uncollected());
    ASSERT_EQ(log().store().versions().size(), 5u);
    App::TransactionStore::collections(true);
    App::TransactionStore::graphWalks(true);

    // The next job has the collection queued behind it. Held until the
    // flush is waiting, whatever the box's speed
    App::transactionLogSeamHold(true);
    doc()->openTransaction("edit");
    obj->Integer.setValue(100);
    doc()->commitTransaction();
    log().flush();
    EXPECT_EQ(App::TransactionStore::graphWalks(), 0) << "the flush waited for a walk";
    EXPECT_EQ(App::TransactionStore::collections(), 0);
    EXPECT_TRUE(log().store().uncollected()) << "what it left is forgotten";

    // Some more, and nobody waiting: it goes through by itself
    for (int i = 0; i < 8; ++i) {
        editAndVersion(doc(), obj, 200 + i);
        log().flush();
    }
    App::TransactionStore::collections(true);
    doc()->openTransaction("edit");
    obj->Integer.setValue(300);
    doc()->commitTransaction();
    EXPECT_TRUE(collectedByItself());
    EXPECT_FALSE(log().store().uncollected());
    EXPECT_EQ(log().store().versions().size(), 5u);
}

// Register 1103. With every edit flushed at once a collection that always
// gave way would be put off for ever, and the store would only grow: past
// 64 versions' leavings one goes through, waited for.
TEST_F(TransactionLogTest, whatVersionsLeftIsCollectedInARunOfEditsWithNoPause)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(5);
    log().flush();
    App::TransactionStore::collections(true);
    for (int i = 0; i < 72; ++i) {
        // held until each flush waits, so that each one has it give way
        App::transactionLogSeamHold(true);
        editAndVersion(doc(), obj, i);
        log().flush();
    }
    EXPECT_GE(App::TransactionStore::collections(), 1);
    EXPECT_EQ(log().store().versions().size(), 5u);
}

// Register 1103. The user's own Save collects at once: the file is to hold
// only what is kept.
TEST_F(TransactionLogTest, aSaveCollectsWhatVersionsLeft)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(2);
    for (int i = 0; i < 6; ++i)
        editAndVersion(doc(), obj, i);
    ASSERT_TRUE(log().store().uncollected());
    const std::string path = tmp() + "txnlog-save-collects.TStd";
    removeAtEnd(path);
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    EXPECT_FALSE(log().store().uncollected());
}

// Register 1103. A session that ended, or died, between dropping versions
// and collecting what they left: the log says so, and the next session that
// opens it collects.
TEST_F(TransactionLogTest, whatACrashedSessionLeftIsCollectedByTheNext)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(5);
    for (int i = 0; i < 9; ++i)
        editAndVersion(doc(), obj, i);
    ASSERT_TRUE(log().store().uncollected());
    log().flush();

    const std::string crashed = tmp() + "txnlog-crashed-uncollected";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    const std::string from = doc()->TransientDir.getStrValue() + "/history";
    Base::FileInfo(crashed + "/history").createDirectories();
    Base::FileInfo(crashed + "/blobs").createDirectories();
    removeAtEnd(crashed);
    for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
        if (file.isFile())
            ASSERT_TRUE(file.copyTo((crashed + "/history/" + file.fileName()).c_str()));
    }

    App::TransactionStore::collections(true);
    auto again = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(again);
    const std::string name = again->getName();
    auto robj = dynamic_cast<App::FeatureTest*>(again->getObject("Obj"));
    ASSERT_TRUE(robj);
    EXPECT_EQ(robj->Integer.getValue(), 8);
    // The recovery's own reads of the log have the first try give way; some
    // more versions, and nobody waiting. A collection is queued behind a job
    // posted, never by the log's thread itself, and that thread counts the
    // versions dropped as it comes to them: so the user goes on working
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(30);
    for (int i = 0; App::TransactionStore::collections() < 1; ++i) {
        ASSERT_LT(std::chrono::steady_clock::now(), end) << "not collected after " << i
                                                         << " versions";
        editAndVersion(again, robj, 100 + i);
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    App::GetApplication().closeDocument(name.c_str());
}

// Register 1103. The store's side: versions dropped are gone at once, what
// only they held stays and is said to wait, over a close and an open too; a
// collection told to give way in the middle of its reading changes nothing;
// one that goes through leaves what evictVersions() leaves.
TEST_F(TransactionLogTest, whatDroppedVersionsHeldWaitsForACollection)
{
    const std::string pathA = tmp() + "txnlog-dropped-a.db";
    const std::string pathB = tmp() + "txnlog-dropped-b.db";
    const std::string skel(40, 'c');
    auto part = [](int version, int i) {
        return App::hashBytes(std::to_string(version) + " part " + std::to_string(i));
    };
    std::string composites[2];
    int64_t nums[2] = {0, 0};
    constexpr int parts = 1500;   // enough for SQLite to ask, and the walk
    {
        auto store = App::TransactionStore::openSQLite(pathA);
        auto put = [&](const std::string& hash, const char* kind, const std::string& bytes,
                       std::vector<App::LogRef> refs = {}) {
            App::LogEntity e;
            e.hash = hash;
            e.kind = kind;
            e.size = bytes.size();
            e.data = bytes;
            e.refs = std::move(refs);
            store->putEntity(e);
        };
        store->beginBatch();
        put(skel, "skeleton", "<a>");
        for (int v = 0; v < 2; ++v) {
            std::string data = "skeleton " + skel + "\nc Obj\n";
            for (int i = 0; i < parts; ++i) {
                put(part(v, i), "prop", std::to_string(i));
                data += "p " + std::to_string(i) + " " + part(v, i) + " P" + std::to_string(i)
                    + "\n";
            }
            composites[v] = App::hashBytes(data);
            put(composites[v], "composite", data, {App::LogRef {skel, "skeleton", ""}});
            App::LogVersion version;
            version.kind = "unnamed";
            store->addVersion(version, {{"Document.xml", composites[v]}});
            nums[v] = version.num;
        }
        store->commitBatch();
        EXPECT_FALSE(store->uncollected());
        store->copyTo(pathB);

        store->dropVersions({nums[0]});
        App::LogVersion gone;
        EXPECT_FALSE(store->getVersion(nums[0], gone));
        EXPECT_EQ(store->versions().size(), 1u);
        EXPECT_TRUE(store->uncollected());
        EXPECT_TRUE(store->hasEntity(composites[0]));
    }
    auto store = App::TransactionStore::openSQLite(pathA);
    EXPECT_TRUE(store->uncollected()) << "forgotten over a close and an open";

    // Told to give way at each of its asks in turn, as long as there is
    // one: before a statement, inside one, in the walk, in the deleting
    int asks = 0;
    int stopAt = 0;
    bool through = false;
    for (int step = 0; !through && step < 200; ++step) {
        asks = 0;
        stopAt = 1 + step * 7;
        through = store->collect([&]() { return ++asks >= stopAt; });
        if (through)
            break;
        ASSERT_TRUE(store->uncollected()) << "gave way at ask " << stopAt;
        ASSERT_TRUE(store->hasEntity(composites[0])) << "gave way at ask " << stopAt;
        ASSERT_TRUE(store->hasEntity(part(0, parts - 1))) << "gave way at ask " << stopAt;
        ASSERT_TRUE(store->hasEntity(part(1, 0))) << "gave way at ask " << stopAt;
    }
    EXPECT_GT(stopAt, 1) << "never asked";
    EXPECT_TRUE(through);
    EXPECT_FALSE(store->uncollected());
    EXPECT_FALSE(store->hasEntity(composites[0]));
    EXPECT_FALSE(store->hasEntity(part(0, 0)));
    EXPECT_TRUE(store->hasEntity(composites[1]));
    EXPECT_TRUE(store->hasEntity(part(1, parts - 1)));

    auto other = App::TransactionStore::openSQLite(pathB);
    other->evictVersions({nums[0]});
    EXPECT_EQ(store->differences(pathB), std::vector<std::string>());
    store.reset();
    other.reset();
    Base::FileInfo(pathA).deleteFile();
    Base::FileInfo(pathB).deleteFile();
}

TEST_F(TransactionLogTest, aNamedVersionIsAFullAnchor)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    std::vector<long> values(5000);
    for (size_t i = 0; i < values.size(); ++i)
        values[i] = static_cast<long>(i * 7919);
    auto edit = [&](int i) {
        values[100 * i] = -1 - i;
        doc()->openTransaction("edit");
        obj->IntegerList.setValues(values);
        obj->Integer.setValue(i);
        doc()->commitTransaction();
    };
    auto& l = log();
    auto& store = l.store();
    // The deltas among what version `num` reaches.
    auto deltasOf = [&](int64_t num) {
        std::set<std::string> reached;
        App::LogVersion v;
        EXPECT_TRUE(store.getVersion(num, v));
        reached.insert(v.manifest);
        for (const auto& e : store.manifest(num)) {
            reached.insert(e.hash);
            App::LogEntity ent;
            std::string data;
            App::TransactionLog::Composite c;
            if (store.getEntity(e.hash, ent) && ent.kind == "composite"
                    && l.readBytes(e.hash, data) && c.decode(data)) {
                reached.insert(c.skeleton);
                for (const auto& p : c.parts)
                    reached.insert(p.hash);
            }
        }
        int deltas = 0;
        for (const auto& h : reached) {
            App::LogEntity ent;
            if (store.getEntity(h, ent) && ent.enc == "delta")
                ++deltas;
        }
        return deltas;
    };

    edit(0);
    const int64_t v1 = doc()->snapshotToLog();
    edit(1);
    const int64_t v2 = doc()->snapshotToLog();
    EXPECT_GT(deltasOf(v1), 0);
    ASSERT_TRUE(store.nameVersion(v1, "release"));
    EXPECT_EQ(deltasOf(v1), 0);

    edit(2);
    doc()->snapshotToLog();
    edit(3);
    doc()->snapshotToLog();
    EXPECT_EQ(deltasOf(v1), 0);
    EXPECT_GT(deltasOf(v2), 0);   // an unnamed one is superseded as ever

    ASSERT_TRUE(store.nameVersion(v2, "beta"));
    EXPECT_EQ(deltasOf(v2), 0);

    // Named while its values are the live ones: the edits and the version
    // that supersede them leave them full.
    edit(4);
    const int64_t v5 = doc()->snapshotToLog();
    ASSERT_TRUE(store.nameVersion(v5, "gamma"));
    edit(5);
    edit(6);
    doc()->snapshotToLog();
    EXPECT_EQ(deltasOf(v5), 0);

    doc()->restoreVersion(v1);
    obj = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(obj);
    EXPECT_EQ(obj->Integer.getValue(), 0);
    EXPECT_EQ(obj->IntegerList.getValues()[0], -1);
    EXPECT_EQ(obj->IntegerList.getValues()[100], 100 * 7919);
}

// Sec 37.4 P4: commits that write the one same property by hand, close
// together, by one author under one name, fold into one row and one undo
// step; a recompute's records between them go with the earlier commits.
TEST_F(TransactionLogTest, aRunOnOnePropertyFoldsIntoOneStep)
{
    const long window = App::DocumentParams::getTransactionLogCoalesceSeconds();
    App::DocumentParams::setTransactionLogCoalesceSeconds(60);
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    auto& store = log().store();
    const size_t rows = store.transactions().size();
    const int undos = doc()->getAvailableUndos();

    for (int i = 1; i <= 5; ++i) {
        doc()->openTransaction("Edit");
        obj->Integer.setValue(i);
        doc()->recompute();
        doc()->commitTransaction();
    }
    EXPECT_EQ(doc()->getAvailableUndos(), undos + 1);
    doc()->snapshotToLog();   // the last after in hand
    std::vector<App::LogTransaction> edits;
    size_t records = 0;
    for (const auto& t : store.transactions()) {
        if (t.name == "Edit")
            edits.push_back(t);
        else if (t.kind == "recompute")
            ++records;
    }
    ASSERT_EQ(edits.size(), 1U);
    EXPECT_GE(records, 1U);   // the last commit's recompute record stays
    EXPECT_LE(store.transactions().size(), rows + 3);   // the row, its record, the snapshot's
    App::LogOp set;
    for (const auto& o : store.ops(edits.front().seq)) {
        if (o.op == "set" && o.prop == "Integer")
            set = o;
    }
    ASSERT_EQ(set.prop, "Integer");
    App::CapturedValue before, after;
    ASSERT_TRUE(log().readValue(set.vbefore, before));
    ASSERT_TRUE(log().readValue(set.vafter, after));
    EXPECT_NE(before.fragment.find("value=\"4711\""), std::string::npos) << before.fragment;
    EXPECT_NE(after.fragment.find("value=\"5\""), std::string::npos) << after.fragment;

    // One undo takes the run back, one redo does it again.
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 4711);   // FeatureTest's default
    EXPECT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 5);

    // Another property, another name, a recompute's write by hand: a step
    // of its own each.
    const int folded = doc()->getAvailableUndos();
    doc()->openTransaction("Edit");
    obj->Float.setValue(1.5);
    doc()->commitTransaction();
    doc()->openTransaction("Other");
    obj->Float.setValue(2.5);
    doc()->commitTransaction();
    doc()->openTransaction("Other");
    obj->Float.setValue(3.5);
    obj->Integer.setValue(9);
    doc()->commitTransaction();
    EXPECT_EQ(doc()->getAvailableUndos(), folded + 3);
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 5);
    EXPECT_DOUBLE_EQ(obj->Float.getValue(), 2.5);
    EXPECT_TRUE(doc()->undo());
    EXPECT_DOUBLE_EQ(obj->Float.getValue(), 1.5);

    // Committed, then recomputed: the recompute's own steps between the
    // commits fold in too.
    const int resized = doc()->getAvailableUndos();
    for (int i = 1; i <= 4; ++i) {
        doc()->openTransaction("Resize");
        obj->Integer.setValue(100 + i);
        doc()->commitTransaction();
        obj->touch();
        doc()->recompute();
    }
    EXPECT_EQ(doc()->getAvailableUndos(), resized + 1);
    EXPECT_EQ(obj->Integer.getValue(), 104);
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 5);
    EXPECT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 104);

    // No window, no folding.
    App::DocumentParams::setTransactionLogCoalesceSeconds(0);
    const int plain = doc()->getAvailableUndos();
    for (int i = 0; i < 3; ++i) {
        doc()->openTransaction("Edit");
        obj->Integer.setValue(20 + i);
        doc()->commitTransaction();
    }
    EXPECT_EQ(doc()->getAvailableUndos(), plain + 3);
    App::DocumentParams::setTransactionLogCoalesceSeconds(window);
}

// Sec 37.4 P4: a step marked discrete -- one deliberate gesture of the
// user's, a click that places something -- is never folded into the step
// before it, nor a later step into it; without the mark the run folds as
// the rule says. Undo and redo take back and put back each step alone.
TEST_F(TransactionLogTest, aDiscreteStepIsNeverFolded)
{
    const long window = App::DocumentParams::getTransactionLogCoalesceSeconds();
    App::DocumentParams::setTransactionLogCoalesceSeconds(60);
    auto& app = App::GetApplication();
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();

    // unmarked: two commits of one property, one name, within the window
    // fold into one step (the rule as it stands)
    const int start = doc()->getAvailableUndos();
    for (int i = 1; i <= 2; ++i) {
        doc()->openTransaction("Click");
        obj->Integer.setValue(i);
        doc()->commitTransaction();
    }
    EXPECT_EQ(doc()->getAvailableUndos(), start + 1);

    // marked as each is opened: a step each
    for (int i = 3; i <= 4; ++i) {
        doc()->openTransaction("Click");
        app.markStepDiscrete();
        obj->Integer.setValue(i);
        doc()->commitTransaction();
    }
    EXPECT_EQ(doc()->getAvailableUndos(), start + 3);

    // an unmarked commit of the same property after a discrete one is not
    // folded into it
    doc()->openTransaction("Click");
    obj->Integer.setValue(5);
    doc()->commitTransaction();
    EXPECT_EQ(doc()->getAvailableUndos(), start + 4);

    // marked after its write, the document's step open already: the same
    doc()->openTransaction("Click");
    obj->Integer.setValue(6);
    app.markStepDiscrete();
    doc()->commitTransaction();
    doc()->openTransaction("Click");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    EXPECT_EQ(doc()->getAvailableUndos(), start + 6);

    // each step alone, back and forth
    for (int want : {6, 5, 4, 3, 2}) {
        EXPECT_TRUE(doc()->undo());
        EXPECT_EQ(obj->Integer.getValue(), want);
    }
    for (int want : {3, 4, 5, 6, 7}) {
        EXPECT_TRUE(doc()->redo());
        EXPECT_EQ(obj->Integer.getValue(), want);
    }
    App::DocumentParams::setTransactionLogCoalesceSeconds(window);
}

TEST_F(TransactionLogTest, restoresAVersion)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    obj->String.setValue("one");
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 1);

    doc()->openTransaction("edit");
    obj->Integer.setValue(2);
    obj->String.setValue("two");
    doc()->commitTransaction();
    doc()->openTransaction("add");
    make("Later");
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 2);
    ASSERT_TRUE(doc()->getObject("Later"));

    // A snapshot is written the way an archive is (sec 23.9, "one
    // format"): one Document.xml, never split, whatever the property says.
    for (auto& e : log().store().manifest(1))
        EXPECT_NE(e.entry, "Obj.xml");
    // Back to version 1 (sec 24.5): one transaction -- the same object,
    // as it was, the later one gone -- and the log going on from there.
    const long laterId = doc()->getObject("Later")->getID();
    ASSERT_TRUE(doc()->restoreVersion(1));
    auto restored = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_EQ(restored, obj);
    EXPECT_EQ(restored->Integer.getValue(), 1);
    EXPECT_STREQ(restored->String.getValue(), "one");
    EXPECT_FALSE(doc()->getObject("Later"));
    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 1u);
    EXPECT_EQ(txns.back().kind, "restore");
    EXPECT_EQ(txns.back().name, "Restore version 1");
    EXPECT_EQ(store.versions().size(), 2u);   // a restore is not a new version
    EXPECT_EQ(doc()->getAvailableUndoNames().front(), "Restore version 1");
    EXPECT_FALSE(App::GetApplication().getDocument("VersionRestore"));
    EXPECT_EQ(App::GetApplication().getActiveDocument(), doc());

    // Undoable like any step: back to where it was, Later under its id.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 2);
    ASSERT_TRUE(doc()->getObject("Later"));
    EXPECT_EQ(doc()->getObject("Later")->getID(), laterId);
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 1);
    EXPECT_FALSE(doc()->getObject("Later"));

    doc()->openTransaction("after");
    restored->Integer.setValue(3);
    doc()->commitTransaction();
    txns = store.transactions();
    EXPECT_EQ(txns.back().name, "after");

    // Forward again, to version 2: Later comes back under its id.
    ASSERT_TRUE(doc()->restoreVersion(2));
    restored = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(restored);
    EXPECT_EQ(restored->Integer.getValue(), 2);
    ASSERT_TRUE(doc()->getObject("Later"));
    EXPECT_EQ(doc()->getObject("Later")->getID(), laterId);
    // Already version 2: nothing to do, no step.
    const int steps = doc()->getAvailableUndos();
    ASSERT_TRUE(doc()->restoreVersion(2));
    EXPECT_EQ(doc()->getAvailableUndos(), steps);
    EXPECT_THROW(doc()->restoreVersion(99), Base::Exception);
}

TEST_F(TransactionLogTest, anAdoptedHistoryIsAFileOfItsOwn)
{
    // The log continues in a copy of the history the file carries, made by
    // the file system where it can share the content (register 840): what is
    // written from there on is not in the file's.
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const std::string path = tmp() + "txnlog-own.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    const std::string copy = tmp() + "txnlog-own-copy.TStd";
    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));

    App::Document* opened = App::GetApplication().openDocument(copy.c_str(), false);
    ASSERT_TRUE(opened);
    const std::string name = opened->getName();
    auto history = Base::freecad_dynamic_cast<App::PropertyHistory>(opened->getPropertyByName("History"));
    ASSERT_TRUE(history);
    const std::string theirs = history->databasePath();
    const std::string ours = opened->getTransactionLog()->path();
    ASSERT_NE(theirs, ours);
    EXPECT_FALSE(std::filesystem::equivalent(theirs, ours));
    EXPECT_EQ(std::filesystem::hard_link_count(ours), 1u);
    const std::string before = App::FileBlobManager::hashFile(theirs.c_str());
    ASSERT_FALSE(before.empty());

    // static_cast: FeatureTest is not exported, so its type id does not link here
    auto theirObj = static_cast<App::FeatureTest*>(opened->getObject("Obj"));
    ASSERT_TRUE(theirObj);
    opened->setUndoMode(1);
    for (int i = 0; i < 50; ++i) {
        opened->openTransaction("more");
        theirObj->Integer.setValue(100 + i);
        opened->commitTransaction();
    }
    opened->getTransactionLog()->flush();
    EXPECT_GE(opened->getTransactionLog()->store().transactions().size(), 50u);
    EXPECT_EQ(App::FileBlobManager::hashFile(theirs.c_str()), before);
    App::GetApplication().closeDocument(name.c_str());
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(copy).deleteFile();
}

TEST_F(TransactionLogTest, embeddedHistoryRoundTrips)
{
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 1);
    ASSERT_TRUE(log().store().nameVersion(1, "v1"));
    doc()->openTransaction("edit");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    const int64_t seqBefore = log().lastSeq();

    const std::string path = tmp() + "txnlog-embed.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    // The save embedded the copy and named the version it becomes.
    auto history = Base::freecad_dynamic_cast<App::PropertyHistory>(doc()->getPropertyByName("History"));
    ASSERT_TRUE(history);
    EXPECT_FALSE(history->isEmpty());
    auto version = Base::freecad_dynamic_cast<App::PropertyString>(doc()->getPropertyByName("Version"));
    ASSERT_TRUE(version);
    EXPECT_EQ(std::string(version->getValue()).substr(0, 2), "2 ");
    {
        zipios::ZipFile zip(path);
        bool db = false;
        for (const auto& entry : zip.entries())
            db = db || entry->getName().find(".db") != std::string::npos;
        EXPECT_TRUE(db);
    }

    // Opened elsewhere: the log continues from the embedded copy -- the
    // ops are there, v1 is there, and the file as found is version 2.
    const std::string copy = tmp() + "txnlog-embed-copy.TStd";
    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));
    App::Document* opened = App::GetApplication().openDocument(copy.c_str(), false);
    ASSERT_TRUE(opened);
    auto olog = opened->getTransactionLog();
    ASSERT_TRUE(olog);
    auto& store = olog->store();
    auto txns = store.transactions();
    // The rows before v1, the oldest version the file carries, stay
    // behind (sec 37.4 P1); v1's own row, `create`, starts the copy.
    ASSERT_FALSE(txns.empty());
    EXPECT_EQ(txns.front().name, "create");
    std::set<std::string> names;
    for (const auto& t : txns)
        names.insert(t.name);
    EXPECT_TRUE(names.count("edit"));
    EXPECT_EQ(txns.back().kind, "restore");
    // The copy is taken before the save's own record; the restore follows.
    // The save's stamps are bookkeeping, no transaction (sec 27.5).
    EXPECT_EQ(txns.back().seq, seqBefore + 1);
    auto versions = store.versions();
    ASSERT_EQ(versions.size(), 2u);
    EXPECT_EQ(versions[0].num, 1);
    EXPECT_EQ(versions[0].kind, "named");
    EXPECT_EQ(versions[0].name, "v1");
    EXPECT_EQ(versions[1].num, 2);
    EXPECT_EQ(versions[1].kind, "unnamed");
    // The copy carries no cache-tier values, and reads its own ops' values.
    bool sawValue = false;
    for (auto& t : txns) {
        if (t.name != "edit")
            continue;
        for (auto& o : store.ops(t.seq)) {
            if (!o.vbefore.empty()) {
                EXPECT_TRUE(store.hasEntity(o.vbefore));
                sawValue = true;
            }
        }
    }
    EXPECT_TRUE(sawValue);
    // v1 restores from the embedded history.
    ASSERT_TRUE(opened->restoreVersion(1));
    EXPECT_EQ(static_cast<App::FeatureTest*>(opened->getObject("Obj"))->Integer.getValue(), 1);
    App::GetApplication().closeDocument(opened->getName());

    // A copy without history carries none, and the live document keeps its.
    const std::string plain = tmp() + "txnlog-embed-plain.TStd";
    ASSERT_TRUE(doc()->saveCopy(plain.c_str(), false));
    EXPECT_FALSE(history->isEmpty());
    {
        zipios::ZipFile zip(plain);
        for (const auto& entry : zip.entries())
            EXPECT_EQ(entry->getName().find(".db"), std::string::npos) << entry->getName();
    }
    Base::FileInfo(plain).deleteFile();

    // Saved again without the mode: the property is emptied, nothing
    // embedded, and an open finds no history to continue from.
    App::DocumentParams::setTransactionLog(1);
    ASSERT_TRUE(doc()->save());
    EXPECT_TRUE(history->isEmpty());
    // (a copy onto a file that is there fails on Windows)
    Base::FileInfo(copy).deleteFile();
    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));
    opened = App::GetApplication().openDocument(copy.c_str(), false);
    ASSERT_TRUE(opened);
    EXPECT_EQ(opened->getTransactionLog()->store().versions().size(), 1u);
    App::GetApplication().closeDocument(opened->getName());

    Base::FileInfo(path).deleteFile();
    Base::FileInfo(copy).deleteFile();
}

}  // namespace

// Sec 23.1 / 23.2: an entity re-encoded as a delta against another reads
// back the same bytes under the same hash, a chain decodes through its
// bases, and the collector holds a base for as long as a delta needs it.
TEST_F(TransactionLogTest, deltaChainReadsAndHolds)
{
    std::string base(4000, 'a');
    for (size_t i = 0; i < base.size(); i += 97)
        base[i] = 'b' + (i % 20);
    std::string mid = base;
    mid.replace(1000, 10, "MIDDLE----");
    std::string top = mid;
    top.replace(3000, 10, "TOP-------");

    std::string patch;
    ASSERT_TRUE(App::TransactionLog::deltaEncode(mid, top, patch));
    EXPECT_LT(patch.size(), 400u);
    std::string back;
    ASSERT_TRUE(App::TransactionLog::deltaDecode(patch, top, mid.size(), back));
    EXPECT_EQ(back, mid);

    // Three xml entities as three versions would hold them: the newest is
    // full, the two older ones are reverse deltas toward it.
    auto& l = log();
    auto& store = l.store();
    auto put = [&](const std::string& bytes) {
        App::CapturedValue v;
        v.fragment = bytes;
        v.ok = true;
        // putValue is the worker's; a flushed store with no worker job
        // in flight is the same thing for a test.
        App::LogEntity e;
        e.kind = "xml";
        e.hash = App::hashBytes(bytes);
        e.size = bytes.size();
        e.data = bytes;
        store.putEntity(e);
        return e.hash;
    };
    const std::string hBase = put(base), hMid = put(mid), hTop = put(top);
    std::string p;
    ASSERT_TRUE(App::TransactionLog::deltaEncode(mid, top, p));
    store.reencodeEntity(hMid, "delta", hTop, p);
    ASSERT_TRUE(App::TransactionLog::deltaEncode(base, mid, p));
    store.reencodeEntity(hBase, "delta", hMid, p);

    App::LogEntity e;
    ASSERT_TRUE(store.getEntity(hBase, e));
    EXPECT_EQ(e.enc, "delta");
    EXPECT_EQ(e.base, hMid);
    EXPECT_EQ(store.basedOn(hMid), std::vector<std::string> {hBase});
    std::string bytes;
    ASSERT_TRUE(l.readBytes(hBase, bytes));
    EXPECT_EQ(bytes, base);
    ASSERT_TRUE(l.readBytes(hMid, bytes));
    EXPECT_EQ(bytes, mid);

    // Only the oldest is rooted (a manifest names it); the collector must
    // keep both bases it decodes through, and drop them once it goes.
    App::LogVersion v;
    v.seq = store.lastSeq();
    store.addVersion(v, {{"Document.xml", hBase}});
    store.truncate(store.lastSeq() + 1);
    EXPECT_TRUE(store.hasEntity(hBase));
    EXPECT_TRUE(store.hasEntity(hMid));
    EXPECT_TRUE(store.hasEntity(hTop));
    ASSERT_TRUE(l.readBytes(hBase, bytes));
    EXPECT_EQ(bytes, base);
    store.evictVersion(v.num);
    EXPECT_FALSE(store.hasEntity(hBase));
    EXPECT_FALSE(store.hasEntity(hMid));
    EXPECT_FALSE(store.hasEntity(hTop));
}

// Register 1369: the size a row says is out of a file, and makes no room for
// itself. Here it is more than any computer has.
TEST_F(TransactionLogTest, aSizeThatIsNotTrueMakesNoRoom)
{
    const std::uint64_t much = std::uint64_t(1) << 60U;
    std::string base(4000, 'a');
    for (size_t i = 0; i < base.size(); i += 97)
        base[i] = static_cast<char>('b' + (i % 20));
    std::string next = base;
    next.replace(1000, 10, "MIDDLE----");
    std::string patch;
    std::string alone;
    ASSERT_TRUE(App::TransactionLog::deltaEncode(next, base, patch));
    ASSERT_TRUE(App::TransactionLog::deltaEncode(next, std::string(), alone));

    auto& l = log();
    auto& store = l.store();
    auto put = [&](const std::string& bytes, const char* enc, const std::string& onto,
                   const std::string& data, std::uint64_t size) {
        App::LogEntity e;
        e.kind = "xml";
        e.hash = App::hashBytes(bytes + enc);
        e.enc = enc;
        e.base = onto;
        e.size = size;
        e.data = data;
        store.putEntity(e);
        return e.hash;
    };
    const std::string full = put(base, "raw", "", base, base.size());
    std::string bytes;
    // The value is all there: it is read
    EXPECT_TRUE(l.readBytes(put(next, "zstd", "", alone, much), bytes));
    EXPECT_EQ(bytes, next);
    EXPECT_TRUE(l.readBytes(put(next, "delta", full, patch, much), bytes));
    EXPECT_EQ(bytes, next);
    // Cut short, it is not, and nothing is thrown
    EXPECT_FALSE(l.readBytes(put(next + "1", "zstd", "", alone.substr(0, alone.size() / 2), much),
                             bytes));
    EXPECT_FALSE(l.readBytes(put(next + "2", "delta", full, patch.substr(0, patch.size() / 2),
                                 much),
                             bytes));
}

// Sec 23.2, the policy: a property edited in a run leaves the newest value
// full and every older one a patch toward the value that replaced it; a
// version's entries are re-encoded toward the next version's; the chain
// is bounded; and everything reads back byte-identical through it.
TEST_F(TransactionLogTest, reverseDeltasFollowSupersession)
{
    const long hops = App::DocumentParams::getTransactionLogDeltaHops();
    App::DocumentParams::setTransactionLogDeltaHops(3);
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();

    // A big list that changes by one element per edit: what a sketch's
    // Geometry does.
    std::vector<long> values(5000);
    for (size_t i = 0; i < values.size(); ++i)
        values[i] = static_cast<long>(i * 7919);
    std::vector<std::string> afters;
    for (int i = 0; i < 6; ++i) {
        values[100 * i] = -1 - i;
        doc()->openTransaction("edit");
        obj->IntegerList.setValues(values);
        doc()->commitTransaction();
    }
    doc()->snapshotToLog();   // resolves the last after
    auto& l = log();
    auto& store = l.store();

    // Walk the set ops on IntegerList in order: each before is the
    // previous after.
    std::vector<std::string> chain;
    for (auto& t : store.transactions()) {
        for (auto& o : store.ops(t.seq)) {
            if (o.op == "set" && o.prop == "IntegerList" && !o.vbefore.empty())
                chain.push_back(o.vbefore);
        }
    }
    ASSERT_GE(chain.size(), 5u);
    App::LogOp last;
    // The newest after is full; with hops=3 the run re-anchors: at most
    // three deltas hang below any full entity.
    int deltas = 0, fulls = 0, run = 0, longest = 0;
    for (auto& h : chain) {
        App::LogEntity e;
        ASSERT_TRUE(store.getEntity(h, e)) << h;
        if (e.enc == "delta") {
            ++deltas;
            longest = std::max(longest, ++run);
            EXPECT_LT(e.data.size(), e.size / 4) << h;
        }
        else {
            ++fulls;
            run = 0;
        }
        App::CapturedValue v;
        ASSERT_TRUE(l.readValue(h, v));
        EXPECT_EQ(v.fragment.size(), e.size);
    }
    EXPECT_GE(deltas, 3);
    EXPECT_LE(longest, 3);

    // Two more versions: Document.xml of the older is a patch toward the
    // newer's, and the checkout of the older still reads.
    doc()->openTransaction("edit");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    doc()->openTransaction("edit");
    obj->Integer.setValue(8);
    doc()->commitTransaction();
    const int64_t v2 = doc()->snapshotToLog();
    App::LogVersion a, b;
    ASSERT_TRUE(store.getVersion(v1, a));
    ASSERT_TRUE(store.getVersion(v2, b));
    App::LogEntity ea, eb;
    ASSERT_TRUE(store.getEntity(a.docxml_hash, ea));
    ASSERT_TRUE(store.getEntity(b.docxml_hash, eb));
    EXPECT_EQ(ea.enc, "delta");
    EXPECT_EQ(ea.base, b.docxml_hash);
    EXPECT_NE(eb.enc, "delta");
    // A composed version's docxml_hash names its composite (23.9); the
    // older one decodes through the newer and composes to the document.
    std::string bytes;
    ASSERT_TRUE(l.readBytes(a.docxml_hash, bytes));
    EXPECT_EQ(App::hashBytes(bytes), a.docxml_hash);
    App::CapturedValue older;
    ASSERT_TRUE(l.readValue(a.docxml_hash, older));
    EXPECT_NE(older.fragment.find("<FCDocument"), std::string::npos);

    doc()->restoreVersion(v1);
    obj = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(obj);
    EXPECT_EQ(obj->Integer.getValue(), 7);
    EXPECT_EQ(obj->IntegerList.getValues()[500], -6);
    App::DocumentParams::setTransactionLogDeltaHops(hops);
}

/// Sec 23.3: a version is a composite -- a skeleton plus the parts the log
/// already holds -- whether it was written by a save (record mode: every
/// body captured) or composed by a snapshot (compose mode: the sink claims
/// what the log holds and only the rest run Save). Both give the file's
/// bytes back, byte for byte, and the parts are the op values.
TEST_F(TransactionLogTest, composedSnapshotIsTheFile)
{
    // One entry for everything, with a shared-defaults block, so the
    // elision is exercised in both modes (23.3, "shared defaults stay").
    doc()->SplitXML.setValue(false);
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(11);
    obj->String.setValue("eleven");
    make("Plain");
    make("Other");
    doc()->commitTransaction();

    const std::string path = tmp() + "txnlog-composed.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    zipios::ZipFile zip(path);
    std::unique_ptr<std::istream> entry(zip.getInputStream("Document.xml"));
    ASSERT_TRUE(entry);
    const std::string fromFile((std::istreambuf_iterator<char>(*entry)),
                               std::istreambuf_iterator<char>());
    ASSERT_FALSE(fromFile.empty());
    EXPECT_NE(fromFile.find("<Defaults"), std::string::npos) << "no shared-defaults block";

    auto& store = log().store();
    ASSERT_EQ(store.versions().size(), 1u);
    App::LogVersion v1;
    ASSERT_TRUE(store.getVersion(1, v1));
    // Record mode: the entry is a composite whose composition is the
    // archive's bytes, and the version is matched to the file by their
    // SHA-1 as before.
    auto manifest = store.manifest(1);
    ASSERT_FALSE(manifest.empty());
    EXPECT_EQ(manifest[0].entry, "Document.xml");
    App::LogEntity composite;
    ASSERT_TRUE(store.getEntity(manifest[0].hash, composite));
    EXPECT_EQ(composite.kind, "composite");
    EXPECT_EQ(v1.docxml_hash, App::hashBytes(fromFile));
    App::CapturedValue composed;
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_EQ(composed.fragment, fromFile);
    App::LogVersion found;
    ASSERT_TRUE(store.findVersion(App::hashBytes(fromFile), found));
    EXPECT_EQ(found.num, 1);

    // The parts: one per property written, by container and name; the
    // one for Obj.Integer is the op's resolved after value.
    std::string data;
    ASSERT_TRUE(log().readBytes(manifest[0].hash, data));
    App::TransactionLog::Composite c1;
    ASSERT_TRUE(c1.decode(data));
    EXPECT_FALSE(c1.skeleton.empty());
    App::LogEntity skeleton;
    ASSERT_TRUE(store.getEntity(c1.skeleton, skeleton));
    EXPECT_EQ(skeleton.kind, "skeleton");
    std::string integerPart;
    for (const auto& p : c1.parts) {
        if (p.container == obj->getFullName() && p.name == "Integer")
            integerPart = p.hash;
    }
    ASSERT_FALSE(integerPart.empty());
    Head head = replayHead();
    const std::pair<long, std::string> integerKey {obj->getID(), "Integer"};
    EXPECT_EQ(head.values[integerKey], integerPart);
    App::LogEntity part;
    ASSERT_TRUE(store.getEntity(integerPart, part));
    EXPECT_EQ(part.kind, "prop");
    // Elided: the defaults block carries what Plain's untouched
    // properties say, so they are not parts; Obj has the two it changed
    // on top of whatever cannot share a default.
    size_t objParts = 0, plainParts = 0;
    for (const auto& p : c1.parts) {
        if (p.container == obj->getFullName())
            ++objParts;
        else if (p.container == doc()->getObject("Plain")->getFullName())
            ++plainParts;
    }
    EXPECT_EQ(objParts, plainParts + 2);
    std::map<std::string, App::Property*> props;
    obj->getPropertyMap(props);
    EXPECT_LT(plainParts, props.size());

    // Compose mode, nothing changed: every part is claimed, and the
    // composition is still the file's bytes -- the elision by hash agrees
    // with the elision by bytes.
    const bool verify = App::DocumentParams::getTransactionLogVerify();
    App::DocumentParams::setTransactionLogVerify(true);
    ASSERT_EQ(doc()->snapshotToLog(), 2);
    App::DocumentParams::setTransactionLogVerify(verify);
    manifest = store.manifest(2);
    ASSERT_FALSE(manifest.empty());
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_EQ(composed.fragment, fromFile);
    ASSERT_TRUE(log().readBytes(manifest[0].hash, data));
    App::TransactionLog::Composite c2;
    ASSERT_TRUE(c2.decode(data));
    EXPECT_EQ(c2.skeleton, c1.skeleton);
    EXPECT_EQ(c2.parts.size(), c1.parts.size());

    // A change: the changed part is the new op value, the rest are the
    // same entities (the skeleton moves with the object's revision in the
    // <Objects> list, which is meta), and the checkout of the older
    // version is right.
    doc()->openTransaction("edit");
    obj->Integer.setValue(12);
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 3);
    manifest = store.manifest(3);
    ASSERT_TRUE(log().readBytes(manifest[0].hash, data));
    App::TransactionLog::Composite c3;
    ASSERT_TRUE(c3.decode(data));
    ASSERT_EQ(c3.parts.size(), c1.parts.size());
    head = replayHead();
    size_t changed = 0;
    for (size_t i = 0; i < c3.parts.size(); ++i) {
        EXPECT_EQ(c3.parts[i].name, c1.parts[i].name);
        if (c3.parts[i].hash != c1.parts[i].hash) {
            ++changed;
            EXPECT_EQ(c3.parts[i].name, "Integer");
            EXPECT_EQ(c3.parts[i].hash, head.values[integerKey]);
        }
    }
    EXPECT_EQ(changed, 1u);
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_NE(composed.fragment, fromFile);
    EXPECT_NE(composed.fragment.find("<Integer value=\"12\"/>"), std::string::npos);

    ASSERT_TRUE(doc()->restoreVersion(2));
    auto restored = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(restored);
    EXPECT_EQ(restored->Integer.getValue(), 11);
    EXPECT_STREQ(restored->String.getValue(), "eleven");
    ASSERT_TRUE(doc()->restoreVersion(3));
    restored = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(restored);
    EXPECT_EQ(restored->Integer.getValue(), 12);

    // An undo is not an op yet (sec 12): what it changed is serialised
    // again by the next snapshot, and the snapshot is right.
    doc()->openTransaction("edit");
    restored->Integer.setValue(13);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(restored->Integer.getValue(), 12);
    ASSERT_EQ(doc()->snapshotToLog(), 4);
    manifest = store.manifest(4);
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_NE(composed.fragment.find("<Integer value=\"12\"/>"), std::string::npos);
    EXPECT_EQ(composed.fragment.find("<Integer value=\"13\"/>"), std::string::npos);

    removeAtEnd(path);
}

namespace {

/// 800 lines of text, one of them changed when `changed` names it.
std::string blobText(int changed)
{
    std::string s;
    for (int i = 0; i < 800; ++i) {
        s += "line " + std::to_string(i) + " holds " + std::to_string(i == changed ? -1 : i * 7)
            + "\n";
    }
    return s;
}

std::string readFile(const std::string& path)
{
    Base::ifstream in(Base::FileInfo(path), std::ios::in | std::ios::binary);
    return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

}  // namespace

TEST_F(TransactionLogTest, blobsAreEntitiesTheLogHolds)
{
    // Sec 23.16. Undo off: nothing but the property and the log holds a file.
    doc()->setUndoMode(0);
    const std::string tmp = this->tmp();
    auto setContent = [&](App::DocumentObject* obj, const std::string& bytes) {
        const std::string src = tmp + "txnlog-blob.txt";
        {
            Base::ofstream out(Base::FileInfo(src), std::ios::out | std::ios::binary);
            out << bytes;
        }
        doc()->openTransaction("content");
        static_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
            ->setValue(src.c_str(), "data.txt");
        doc()->commitTransaction();
        Base::FileInfo(src).deleteFile();
    };
    auto content = [&]() {
        auto obj = doc()->getObject("Obj");
        EXPECT_TRUE(obj);
        auto prop = obj ? dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
                        : nullptr;
        EXPECT_TRUE(prop);
        return prop ? readFile(prop->getValue()) : std::string();
    };

    doc()->openTransaction("create");
    auto obj = make("Obj");
    ASSERT_TRUE(obj->addDynamicProperty("App::PropertyFileIncluded", "File"));
    doc()->commitTransaction();
    setContent(obj, blobText(-1));

    const std::string path = tmp + "txnlog-blob.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    auto& store = log().store();
    // A version's blob is an entity under the name the archive gives it,
    // stored as the file the log holds.
    auto blobOf = [&](int64_t num) {
        for (const auto& e : store.manifest(num)) {
            App::LogEntity x;
            if (store.getEntity(e.hash, x) && x.kind == "blob" && e.entry.find("Obj.File") == 0)
                return e;
        }
        return App::LogManifestEntry();
    };
    const auto b1 = blobOf(1);
    ASSERT_FALSE(b1.hash.empty());
    EXPECT_EQ(b1.entry, "Obj.File.txt");
    App::LogEntity e1;
    ASSERT_TRUE(store.getEntity(b1.hash, e1));
    EXPECT_EQ(e1.enc, "file");
    EXPECT_EQ(e1.size, blobText(-1).size());
    EXPECT_TRUE(log().heldBlob(b1.hash));

    // One line changes: the next version's file supersedes it, and the
    // older content is a patch toward the newer (sec 23.2), its file let go.
    setContent(obj, blobText(400));
    ASSERT_TRUE(doc()->save());
    const auto b2 = blobOf(2);
    ASSERT_FALSE(b2.hash.empty());
    EXPECT_NE(b2.hash, b1.hash);
    EXPECT_EQ(b2.entry, b1.entry);
    ASSERT_TRUE(store.getEntity(b1.hash, e1));
    EXPECT_EQ(e1.enc, "delta");
    EXPECT_EQ(e1.base, b2.hash);
    EXPECT_LT(e1.data.size() * 10, e1.size);
    EXPECT_FALSE(log().heldBlob(b1.hash));
    EXPECT_FALSE(doc()->getFileBlobManager().find(b1.hash));
    EXPECT_TRUE(log().heldBlob(b2.hash));
    // The op values name the same files, with an edge to them.
    size_t named = 0;
    for (auto& t : store.transactions()) {
        for (auto& o : store.ops(t.seq)) {
            if (o.prop != "File")
                continue;
            for (const auto& ref : {o.vbefore, o.vafter}) {
                App::LogEntity v;
                if (ref.empty() || !store.getEntity(ref, v))
                    continue;
                for (const auto& r : v.refs) {
                    if (r.role == "blob") {
                        EXPECT_TRUE(r.target == b1.hash || r.target == b2.hash) << r.target;
                        ++named;
                    }
                }
            }
        }
    }
    EXPECT_GE(named, 2u);

    // Both versions check out, the older one decoded from its patch; the
    // restore is a transaction the file's change is recorded in (sec 24.8).
    ASSERT_TRUE(doc()->restoreVersion(1));
    EXPECT_EQ(content(), blobText(-1));
    {
        auto last = store.transactions().back();
        EXPECT_EQ(last.kind, "restore");
        bool file = false;
        for (auto& o : store.ops(last.seq))
            file = file || (o.op == "set" && o.prop == "File");
        EXPECT_TRUE(file);
    }
    ASSERT_TRUE(doc()->restoreVersion(2));
    EXPECT_EQ(content(), blobText(400));

    // Something unrelated: no patch to be had, so the older stays a file.
    // With one unnamed version kept, the two before it go, and so do their
    // blobs -- but the ops still name them, so the entities stay.
    std::string noise;
    for (int i = 0; i < 20000; ++i)
        noise += static_cast<char>((i * 7919 + (i >> 3) * 104729) & 0xff);
    setContent(doc()->getObject("Obj"), noise);
    const long keep = App::DocumentParams::getTransactionLogKeepVersions();
    App::DocumentParams::setTransactionLogKeepVersions(1);
    ASSERT_EQ(doc()->snapshotToLog(), 3);
    App::DocumentParams::setTransactionLogKeepVersions(keep);
    EXPECT_EQ(store.versions().size(), 1u);
    App::LogEntity e2;
    ASSERT_TRUE(store.getEntity(b2.hash, e2));
    EXPECT_EQ(e2.enc, "file");
    EXPECT_TRUE(log().heldBlob(b2.hash));
    EXPECT_TRUE(store.hasEntity(b1.hash));

    // Dropping the ops drops the last thing naming them: the entities go,
    // and the log lets go of the file.
    store.truncate(log().lastSeq() + 1);
    EXPECT_FALSE(store.hasEntity(b1.hash));
    EXPECT_FALSE(store.hasEntity(b2.hash));
    EXPECT_FALSE(log().heldBlob(b2.hash));
    EXPECT_FALSE(doc()->getFileBlobManager().find(b2.hash));
    const auto b3 = blobOf(3);
    ASSERT_FALSE(b3.hash.empty());
    EXPECT_TRUE(log().heldBlob(b3.hash));

    Base::FileInfo(path).deleteFile();
}

namespace {

std::map<std::string, App::LogOp> setsByProp(App::TransactionStore& store, int64_t seq)
{
    std::map<std::string, App::LogOp> out;
    for (auto& o : store.ops(seq)) {
        if (o.op == "set")
            out[o.prop] = o;
    }
    return out;
}

}  // namespace

TEST_F(TransactionLogTest, undoAndRedoAreLoggedAsInverses)
{
    // docs/TransactionLogJournal.md sec 24.2: an undo is a transaction of its own
    // whose ops are the undone one's with before and after swapped, naming
    // the row it inverts; a redo inverts the undo. Derived stays derived.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    doc()->recompute();

    doc()->openTransaction("edit");
    obj->Integer.setValue(7);
    doc()->recompute();   // inside the transaction: its outputs are part of the step
    doc()->commitTransaction();
    const int execs = obj->ExecCount.getValue();

    // The recompute's record follows the row it ran in (sec 27.59).
    auto& store = log().store();
    const auto rows = store.transactions();
    ASSERT_GE(rows.size(), 2u);
    EXPECT_EQ(rows.back().kind, "recompute");
    const int64_t edit = rows[rows.size() - 2].seq;
    ASSERT_EQ(rows[rows.size() - 2].name, "edit");

    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 4711);
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 7);
    EXPECT_EQ(obj->ExecCount.getValue(), execs);
    log().resolvePending();

    std::vector<App::LogTransaction> txns;
    for (auto& t : store.transactions(edit)) {
        if (t.kind != "recompute")
            txns.push_back(t);
    }
    ASSERT_EQ(txns.size(), 3u);
    EXPECT_EQ(txns[0].inverts, 0);
    EXPECT_EQ(txns[1].kind, "undo");
    EXPECT_EQ(txns[1].inverts, edit);
    EXPECT_EQ(txns[1].name, "edit");
    EXPECT_EQ(txns[2].kind, "redo");
    EXPECT_EQ(txns[2].inverts, txns[1].seq);

    auto forward = setsByProp(store, edit);
    auto undo = setsByProp(store, txns[1].seq);
    auto redo = setsByProp(store, txns[2].seq);
    for (const char* name : {"Integer", "ExecCount"}) {
        ASSERT_TRUE(forward.count(name)) << name;
        ASSERT_TRUE(undo.count(name)) << name;
        ASSERT_TRUE(redo.count(name)) << name;
        const auto& f = forward[name];
        EXPECT_EQ(f.vbefore.size(), 40u) << name;
        EXPECT_EQ(f.vafter.size(), 40u) << name;
        EXPECT_NE(f.vbefore, f.vafter) << name;
        // The inverse: no new value, the refs swapped.
        EXPECT_EQ(undo[name].vbefore, f.vafter) << name;
        EXPECT_EQ(undo[name].vafter, f.vbefore) << name;
        EXPECT_EQ(redo[name].vbefore, f.vbefore) << name;
        EXPECT_EQ(redo[name].vafter, f.vafter) << name;
    }
    EXPECT_FALSE(forward["Integer"].derived);
    EXPECT_TRUE(forward["ExecCount"].derived);
    EXPECT_FALSE(undo["Integer"].derived);
    EXPECT_TRUE(undo["ExecCount"].derived);
    EXPECT_TRUE(redo["ExecCount"].derived);

    // A recompute with no transaction open is recorded, and goes with the
    // user's step it followed (sec 33.4, which revises 24.1): no step of
    // its own, and one undo takes both.
    obj->touch();
    doc()->recompute();
    const int again = obj->ExecCount.getValue();
    EXPECT_GT(again, execs);
    auto names = doc()->getAvailableUndoNames();
    ASSERT_FALSE(names.empty());
    EXPECT_EQ(names.front(), "edit");
    EXPECT_EQ(doc()->getAvailableRedos(), 0);
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 4711);
    names = doc()->getAvailableUndoNames();
    ASSERT_FALSE(names.empty());
    EXPECT_EQ(names.front(), "create");
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 7);
    EXPECT_EQ(obj->ExecCount.getValue(), again);
}

namespace
{
int stepNamed(App::Document* doc, const std::string& name, bool undo = true)
{
    for (const auto& s : undo ? doc->getAvailableUndoSteps() : doc->getAvailableRedoSteps()) {
        if (s.name == name)
            return s.id;
    }
    return 0;
}
}  // namespace

TEST_F(TransactionLogTest, aGroupOfStepsIsUndoneAndRedoneWhole)
{
    // docs/MultiViewEdit.md sec 12.11: the steps of an edit ended with OK
    // are one group. One undo takes them all, one redo brings them back; a
    // step after the group is a step of its own.
    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    doc()->recompute();
    for (int i = 1; i <= 3; ++i) {
        doc()->openTransaction(("edit " + std::to_string(i)).c_str());
        a->Integer.setValue(i);
        doc()->recompute();
        doc()->commitTransaction();
    }
    doc()->openTransaction("after");
    a->Float.setValue(2.5);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->groupSteps(
        {stepNamed(doc(), "edit 1"), stepNamed(doc(), "edit 2"), stepNamed(doc(), "edit 3")}));
    auto steps = doc()->getAvailableUndoSteps();
    ASSERT_GE(steps.size(), 4u);
    EXPECT_EQ(steps[0].group, 0);
    EXPECT_NE(steps[1].group, 0);
    EXPECT_EQ(steps[1].group, steps[2].group);
    EXPECT_EQ(steps[1].group, steps[3].group);

    // the rows keep the group, keyed by the oldest one's seq
    log().resolvePending();
    std::map<std::string, int64_t> groups;
    for (const auto& t : log().store().transactions())
        groups[t.name] = t.group;
    EXPECT_EQ(groups["after"], 0);
    EXPECT_EQ(groups["edit 1"], steps[1].group);
    EXPECT_EQ(groups["edit 3"], steps[1].group);

    ASSERT_TRUE(doc()->undo());   // the step after
    EXPECT_NEAR(a->Float.getValue(), 47.11, 1e-5);   // its default
    EXPECT_EQ(a->Integer.getValue(), 3);
    ASSERT_TRUE(doc()->undo());   // the group, whole
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_EQ(doc()->getAvailableUndoNames().front(), "create");
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(a->Integer.getValue(), 3);
    EXPECT_NEAR(a->Float.getValue(), 47.11, 1e-5);   // its default
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(a->Float.getValue(), 2.5);
}

TEST_F(TransactionLogTest, aGroupIsOneStepAgainOnStacksRebuiltFromTheLog)
{
    // docs/MultiViewEdit.md sec 12.11: a group is kept in its rows, and the
    // stacks rebuilt from the rows -- a crashed session recovered (sec 25),
    // a branch arrived back on (sec 26) -- have it again, on either stack:
    // one undo or one redo takes it whole. (A plain open starts with no
    // steps, sec 26.4.)
    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    auto edit = [&](const char* name, int value) {
        doc()->openTransaction(name);
        a->Integer.setValue(value);
        doc()->commitTransaction();
    };
    edit("edit 1", 1);
    edit("edit 2", 2);
    ASSERT_TRUE(doc()->groupSteps({stepNamed(doc(), "edit 1"), stepNamed(doc(), "edit 2")}));
    doc()->openTransaction("after");
    a->Float.setValue(2.5);
    doc()->commitTransaction();
    edit("edit 3", 3);
    edit("edit 4", 4);
    ASSERT_TRUE(doc()->groupSteps({stepNamed(doc(), "edit 3"), stepNamed(doc(), "edit 4")}));
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();   // the second group, to redo
    ASSERT_EQ(a->Integer.getValue(), 2);
    log().flush();

    auto rebuilt = [](App::Document* d, App::FeatureTest* obj) {
        const auto undos = d->getAvailableUndoSteps();
        ASSERT_EQ(undos.size(), 4u);
        EXPECT_EQ(undos[0].name, "after");
        EXPECT_EQ(undos[0].group, 0);
        EXPECT_NE(undos[1].group, 0);
        EXPECT_EQ(undos[1].group, undos[2].group);
        EXPECT_EQ(undos[3].group, 0);
        const auto redos = d->getAvailableRedoSteps();
        ASSERT_EQ(redos.size(), 2u);
        EXPECT_NE(redos[0].group, 0);
        EXPECT_EQ(redos[0].group, redos[1].group);
        EXPECT_NE(redos[0].group, undos[1].group);

        ASSERT_TRUE(d->redo()) << d->undoRefusal();   // the second group, whole
        EXPECT_EQ(obj->Integer.getValue(), 4);
        EXPECT_TRUE(d->getAvailableRedoSteps().empty());
        ASSERT_TRUE(d->undo()) << d->undoRefusal();   // and back, whole
        EXPECT_EQ(obj->Integer.getValue(), 2);
        ASSERT_TRUE(d->undo()) << d->undoRefusal();   // the step after
        EXPECT_DOUBLE_EQ(obj->Float.getValue(), 47.11f);
        ASSERT_TRUE(d->undo()) << d->undoRefusal();   // the first group, whole
        EXPECT_EQ(obj->Integer.getValue(), 4711);
        ASSERT_FALSE(d->getAvailableUndoNames().empty());
        EXPECT_EQ(d->getAvailableUndoNames().front(), "create");
    };

    // A crash: the session's directory as it stands, recovered
    const std::string crashed = tmp() + "txnlog-crashed-group";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = doc()->TransientDir.getStrValue() + "/" + sub;
        const std::string to = crashed + "/" + sub;
        Base::FileInfo(to).createDirectories();
        if (!Base::FileInfo(from).isDir())
            continue;
        for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
            if (file.isFile())
                file.copyTo((to + "/" + file.fileName()).c_str());
        }
    }
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    const std::string name = recovered->getName();
    auto ra = dynamic_cast<App::FeatureTest*>(recovered->getObject("A"));
    ASSERT_TRUE(ra);
    {
        SCOPED_TRACE("recovered");
        rebuilt(recovered, ra);
    }
    App::GetApplication().closeDocument(name.c_str());

    // A branch left and arrived back on
    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    a->String.setValue("side");
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    {
        SCOPED_TRACE("back on main");
        rebuilt(doc(), a);
    }
}

TEST_F(TransactionLogTest, aGroupIsUndoneFromUnderAnotherStepAndInPart)
{
    // A step between the group's is passed over and stays (sec 12.11); and
    // undoing down to a step inside the group takes the group to it only.
    doc()->openTransaction("create");
    auto a = make("A");
    auto b = make("B");
    doc()->commitTransaction();
    doc()->recompute();
    doc()->openTransaction("edit 1");
    a->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->openTransaction("between");
    b->Integer.setValue(9);
    doc()->commitTransaction();
    doc()->openTransaction("edit 2");
    a->Float.setValue(1.5);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->groupSteps({stepNamed(doc(), "edit 1"), stepNamed(doc(), "edit 2")}));

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_NEAR(a->Float.getValue(), 47.11, 1e-5);   // its default
    EXPECT_EQ(b->Integer.getValue(), 9);
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_EQ(a->Float.getValue(), 1.5);
    EXPECT_EQ(b->Integer.getValue(), 9);

    // in part: down to edit 2 leaves edit 1
    ASSERT_TRUE(doc()->undo(stepNamed(doc(), "edit 2"))) << doc()->undoRefusal();
    EXPECT_NEAR(a->Float.getValue(), 47.11, 1e-5);   // its default
    EXPECT_EQ(a->Integer.getValue(), 1);
    // and what is left is still a group of one step on each side
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_EQ(b->Integer.getValue(), 9);
}

TEST_F(TransactionLogTest, aLinkMadeSinceToWhatAStepMadeStandsInItsWay)
{
    // docs/MultiViewEdit.md sec 12.11: a step that made an object, linked to
    // by a step made since, is not undone from under it -- the undo would
    // leave the link to nothing. The step in the way is named, and the two
    // undone together go.
    doc()->openTransaction("make B");
    auto b = make("B");
    doc()->commitTransaction();
    doc()->openTransaction("make A");
    auto a = make("A");
    doc()->commitTransaction();
    doc()->openTransaction("link to A");
    b->Link.setValue(a);
    doc()->commitTransaction();
    doc()->openTransaction("after");
    b->Float.setValue(3.0);
    doc()->commitTransaction();

    const int makeA = stepNamed(doc(), "make A");
    const int link = stepNamed(doc(), "link to A");
    EXPECT_FALSE(doc()->undoSteps({makeA}));
    EXPECT_NE(doc()->getObject("A"), nullptr);
    // by the labels the user knows, the step in the way by its name, and what
    // to do -- no ids, no rows (register 645)
    EXPECT_NE(doc()->undoRefusal().find("B.Link refers to A, which this step made"),
              std::string::npos)
        << doc()->undoRefusal();
    EXPECT_NE(doc()->undoRefusal().find("by \"link to A\": undo that first"), std::string::npos)
        << doc()->undoRefusal();
    EXPECT_EQ(doc()->undoRefusal().find(" id "), std::string::npos) << doc()->undoRefusal();
    EXPECT_EQ(doc()->undoRefusal().find("row"), std::string::npos) << doc()->undoRefusal();
    const auto inTheWay = doc()->stepsInTheWay();
    ASSERT_EQ(inTheWay.size(), 1u);
    EXPECT_EQ(inTheWay[0].id, link);
    EXPECT_TRUE(inTheWay[0].author.empty());

    ASSERT_TRUE(doc()->undoSteps({makeA, link})) << doc()->undoRefusal();
    EXPECT_EQ(doc()->getObject("A"), nullptr);
    EXPECT_EQ(b->Link.getValue(), nullptr);
    EXPECT_FLOAT_EQ(b->Float.getValue(), 3.0);   // the step after stays
}

TEST_F(TransactionLogTest, aLinkSetSinceBackToWhatTheStepLeftIsNoConflict)
{
    // Register 644, the user's case on stage 21: a step made an object and
    // linked to it (Create Projection Group: the group, and the page's
    // Views); a later step changed the link and was undone, writing it back
    // to what the step left. The link is the step's own: undone from under
    // the steps after it, the step goes, and the link with it.
    doc()->openTransaction("make B");
    auto b = make("B");
    doc()->commitTransaction();
    doc()->openTransaction("make A and link to it");
    auto a = make("A");
    b->Link.setValue(a);
    doc()->commitTransaction();
    doc()->openTransaction("unlink");
    b->Link.setValue(nullptr);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());  // the link written back, to A
    ASSERT_EQ(b->Link.getValue(), a);
    doc()->openTransaction("after");
    b->Float.setValue(3.0);
    doc()->commitTransaction();

    const int makeA = stepNamed(doc(), "make A and link to it");
    ASSERT_TRUE(doc()->undoSteps({makeA})) << doc()->undoRefusal();
    EXPECT_EQ(doc()->getObject("A"), nullptr);
    EXPECT_EQ(b->Link.getValue(), nullptr);
    EXPECT_FLOAT_EQ(b->Float.getValue(), 3.0);  // the step after stays
}

TEST_F(TransactionLogTest, aReferenceTheUndoWouldBreakStandsInItsWay)
{
    // An expression set since on what the step added: its undo would leave
    // the expression naming nothing, and is refused, naming the step.
    doc()->openTransaction("make");
    auto a = make("A");
    auto b = make("B");
    doc()->commitTransaction();
    doc()->openTransaction("add Extra");
    a->addDynamicProperty("App::PropertyInteger", "Extra");
    doc()->commitTransaction();
    doc()->openTransaction("refer to Extra");
    b->setExpression(App::ObjectIdentifier::parse(b, "Integer"),
                     std::shared_ptr<App::Expression>(App::Expression::parse(b, "A.Extra + 1")));
    doc()->commitTransaction();
    doc()->recompute();

    const int add = stepNamed(doc(), "add Extra");
    const int refer = stepNamed(doc(), "refer to Extra");
    EXPECT_FALSE(doc()->undoSteps({add}));
    EXPECT_NE(a->getPropertyByName("Extra"), nullptr);
    const auto inTheWay = doc()->stepsInTheWay();
    ASSERT_FALSE(inTheWay.empty()) << doc()->undoRefusal();
    EXPECT_EQ(inTheWay[0].id, refer);
    ASSERT_TRUE(doc()->undoSteps({add, refer})) << doc()->undoRefusal();
    EXPECT_EQ(a->getPropertyByName("Extra"), nullptr);
}

TEST_F(TransactionLogTest, anUndoThatLeavesAnObjectCleanLeavesItsLinksClean)
{
    // docs/TransactionLogJournal.md sec 24.17: a link is touched while its
    // target has changed since it was purged. An undo writes the target
    // back, and the object linking to it -- up to date by the rows, its
    // output written back too -- must not run again at the next recompute.
    doc()->openTransaction("create");
    auto a = make("A");
    auto b = make("B");
    a->Link.setValue(b);
    doc()->commitTransaction();
    doc()->recompute();
    ASSERT_FALSE(a->mustExecute());

    doc()->openTransaction("edit");
    b->Integer.setValue(7);
    doc()->recompute();
    doc()->commitTransaction();
    ASSERT_FALSE(a->mustExecute());

    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(b->Integer.getValue(), 4711);
    EXPECT_FALSE(a->isTouched());
    EXPECT_FALSE(a->Link.isTouched());
    EXPECT_FALSE(a->mustExecute());
    ASSERT_TRUE(doc()->redo());
    EXPECT_FALSE(a->Link.isTouched());
    EXPECT_FALSE(a->mustExecute());
}

TEST_F(TransactionLogTest, aWriteFinishingItsOwnersRecomputeIsDerived)
{
    // docs/TransactionLogJournal.md sec 10.2: what an object writes to its
    // own properties inside a TransactionDerived -- the end of a recompute
    // run on in a thread -- is derived, as what execute() writes is; what
    // it writes to another object's, and anything outside, is not.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    auto other = make("Other");
    doc()->commitTransaction();
    doc()->recompute();

    doc()->openTransaction("finish");
    {
        App::TransactionDerived derived(obj);
        EXPECT_TRUE(App::TransactionDerived::active(obj));
        EXPECT_FALSE(App::TransactionDerived::active(other));
        obj->Integer.setValue(5);
        other->Integer.setValue(6);
    }
    EXPECT_FALSE(App::TransactionDerived::active(obj));
    obj->Float.setValue(1.5);
    doc()->commitTransaction();
    log().resolvePending();

    auto& store = log().store();
    int64_t seq = 0;
    for (auto& t : store.transactions()) {
        if (t.name == "finish")
            seq = t.seq;
    }
    ASSERT_GT(seq, 0);
    std::map<std::pair<long, std::string>, bool> derived;
    for (auto& o : store.ops(seq)) {
        if (o.op == "set")
            derived[{o.cid, o.prop}] = o.derived;
    }
    const long id = obj->getID();
    const long otherId = other->getID();
    ASSERT_TRUE(derived.count({id, "Integer"}));
    ASSERT_TRUE(derived.count({otherId, "Integer"}));
    ASSERT_TRUE(derived.count({id, "Float"}));
    EXPECT_TRUE((derived[{id, "Integer"}]));
    EXPECT_FALSE((derived[{otherId, "Integer"}]));
    EXPECT_FALSE((derived[{id, "Float"}]));
}

TEST_F(TransactionLogTest, coldUndoRevertsFromTheLog)
{
    // docs/TransactionLogJournal.md sec 24.3: past the hot window a step keeps its
    // name and log row only, and undoing it applies the row reversed from
    // the log -- objects recreated under their id and name, dynamic
    // properties added back, links restored.
    doc()->setMaxUndoStackSize(2);
    doc()->openTransaction("create");
    auto a = make("A");
    auto b = make("B");
    doc()->commitTransaction();
    const long idB = b->getID();

    doc()->openTransaction("link");
    a->Link.setValue(b);
    doc()->commitTransaction();

    doc()->openTransaction("dyn");
    auto note = b->addDynamicProperty("App::PropertyString", "Note", "Extra", "a note");
    ASSERT_TRUE(note);
    static_cast<App::PropertyString*>(note)->setValue("hi");
    doc()->commitTransaction();

    doc()->openTransaction("remove");
    a->Link.setValue(nullptr);
    doc()->removeObject("B");
    doc()->commitTransaction();

    for (int i = 1; i <= 4; ++i) {
        doc()->openTransaction("edit");
        a->Integer.setValue(i);
        doc()->commitTransaction();
    }
    ASSERT_EQ(doc()->getAvailableUndos(), 8);
    EXPECT_EQ(doc()->getAvailableUndoNames()[7], "create");

    auto check = [&](int undone) {
        SCOPED_TRACE(undone);
        a = static_cast<App::FeatureTest*>(doc()->getObject("A"));
        auto bb = static_cast<App::FeatureTest*>(doc()->getObject("B"));
        if (undone == 8) {
            EXPECT_FALSE(a);
            EXPECT_FALSE(bb);
            return;
        }
        ASSERT_TRUE(a);
        EXPECT_EQ(a->Integer.getValue(), undone >= 4 ? 4711 : 4 - undone);
        // Undone in order: four edits, the remove, the dynamic property,
        // the link, the create.
        EXPECT_EQ(bool(bb), undone >= 5);
        EXPECT_EQ(a->Link.getValue(), undone == 5 || undone == 6 ? bb : nullptr);
        if (bb) {
            EXPECT_EQ(bb->getID(), idB);
            auto p = bb->getPropertyByName("Note");
            EXPECT_EQ(bool(p), undone == 5);
            if (p) {
                EXPECT_STREQ(static_cast<App::PropertyString*>(p)->getValue(), "hi");
                EXPECT_STREQ(bb->getPropertyGroup(p), "Extra");
            }
        }
    };

    for (int round = 0; round < 2; ++round) {
        for (int i = 1; i <= 8; ++i) {
            ASSERT_TRUE(doc()->undo()) << "round " << round << " undo " << i;
            check(i);
        }
        EXPECT_FALSE(doc()->undo());
        for (int i = 7; i >= 0; --i) {
            ASSERT_TRUE(doc()->redo()) << "round " << round << " redo " << 8 - i;
            check(i);
        }
    }

    auto& store = log().store();
    int undos = 0, redos = 0;
    for (auto& t : store.transactions()) {
        if (t.kind == "undo")
            ++undos;
        else if (t.kind == "redo")
            ++redos;
        if (t.kind == "undo" || t.kind == "redo")
            EXPECT_GT(t.inverts, 0) << t.seq;
    }
    EXPECT_EQ(undos, 16);
    EXPECT_EQ(redos, 16);
}

TEST_F(TransactionLogTest, selectiveUndoRefusesWhatChangedSince)
{
    // docs/TransactionLogJournal.md sec 24.4: a row that is not the tip is undone
    // by a new transaction when nothing since touched what it set, and
    // refused when something did.
    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    // The newest row that is not a recompute's record, which follows the
    // row it ran in (sec 27.59).
    auto lastSeq = [&]() {
        const auto rows = log().store().transactions();
        for (auto it = rows.rbegin(); it != rows.rend(); ++it) {
            if (it->kind != "recompute")
                return it->seq;
        }
        return int64_t(0);
    };

    doc()->openTransaction("int");
    a->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t intSeq = lastSeq();
    doc()->openTransaction("float");
    a->Float.setValue(2.5);
    doc()->commitTransaction();
    const int64_t floatSeq = lastSeq();

    // Integer untouched since: undone, Float kept.
    ASSERT_TRUE(doc()->undoLogged(intSeq));
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 2.5);
    auto row = log().store().transactions().back();
    EXPECT_EQ(row.kind, "undo");
    EXPECT_EQ(row.inverts, intSeq);
    EXPECT_EQ(row.name, "Undo int");
    EXPECT_EQ(doc()->getAvailableUndoNames().front(), "Undo int");

    // Undone already: the row's Integer is not what it left any more.
    EXPECT_FALSE(doc()->undoLogged(intSeq));

    // Float changed since: refused, nothing moves.
    doc()->openTransaction("float again");
    a->Float.setValue(3.5);
    doc()->commitTransaction();
    const size_t rows = log().store().transactions().size();
    EXPECT_FALSE(doc()->undoLogged(floatSeq));
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 3.5);
    EXPECT_EQ(log().store().transactions().size(), rows);

    // The selective undo is an undo step like any: undo the float edit,
    // then the selective undo itself.
    ASSERT_TRUE(doc()->undo());
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(a->Integer.getValue(), 1);

    // A created object edited since cannot be uncreated.
    doc()->openTransaction("make B");
    auto b = make("B");
    doc()->commitTransaction();
    const int64_t makeSeq = lastSeq();
    doc()->openTransaction("edit B");
    b->Integer.setValue(9);
    doc()->commitTransaction();
    EXPECT_FALSE(doc()->undoLogged(makeSeq));
    EXPECT_TRUE(doc()->getObject("B"));

    // A derived value is left to recompute: the owner is touched.
    doc()->recompute();
    doc()->openTransaction("string");
    a->String.setValue("x");
    doc()->recompute();
    doc()->commitTransaction();
    const int64_t stringSeq = lastSeq();
    const int execs = a->ExecCount.getValue();
    ASSERT_TRUE(doc()->undoLogged(stringSeq));
    EXPECT_STRNE(a->String.getValue(), "x");
    EXPECT_EQ(a->ExecCount.getValue(), execs);
    EXPECT_TRUE(a->isTouched());
}

TEST_F(TransactionLogTest, severalRowsUndoneAreOneStep)
{
    // docs/TransactionLogJournal.md sec 33.13: several rows undone at once are one
    // transaction, taken back newest first; what the rows of the set did is
    // not held against one another, what any other row did is; and if one
    // is refused none is undone.
    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    auto lastSeq = [&]() {
        const auto rows = log().store().transactions();
        for (auto it = rows.rbegin(); it != rows.rend(); ++it) {
            if (it->kind != "recompute")
                return it->seq;
        }
        return int64_t(0);
    };
    auto step = [&](const char* name, const std::function<void()>& write) {
        doc()->openTransaction(name);
        write();
        doc()->commitTransaction();
        return lastSeq();
    };

    const int64_t intSeq = step("int", [&]() { a->Integer.setValue(1); });
    const int64_t floatSeq = step("float", [&]() { a->Float.setValue(2.5); });
    const int64_t againSeq = step("int again", [&]() { a->Integer.setValue(2); });

    // The older of two rows on one property is refused alone, and goes
    // back with the newer one: that one is undone first.
    EXPECT_FALSE(doc()->undoLogged(intSeq));
    size_t rows = log().store().transactions().size();
    ASSERT_TRUE(doc()->undoLogged(std::vector<int64_t> {intSeq, againSeq}));
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 2.5);
    // One row, which names what it undid and no one row it inverts.
    EXPECT_EQ(log().store().transactions().size(), rows + 1);
    auto row = log().store().transactions().back();
    EXPECT_EQ(row.kind, "undo");
    EXPECT_EQ(row.inverts, 0);
    EXPECT_EQ(row.name, "Undo int, int again");
    EXPECT_EQ(doc()->getAvailableUndoNames().front(), "Undo int, int again");
    // And one step: a single undo brings both back.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(a->Integer.getValue(), 2);
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(a->Integer.getValue(), 4711);

    // A row between two of the set that is not of it is in the way of the
    // older one: neither is undone, and nothing is written.
    const int64_t f1 = step("f1", [&]() { a->Float.setValue(3.5); });
    step("f2", [&]() { a->Float.setValue(4.5); });
    const int64_t f3 = step("f3", [&]() { a->Float.setValue(5.5); });
    rows = log().store().transactions().size();
    auto undos = doc()->getAvailableUndoNames();
    EXPECT_FALSE(doc()->undoLogged(std::vector<int64_t> {f3, f1}));
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 5.5);
    EXPECT_EQ(log().store().transactions().size(), rows);
    EXPECT_EQ(doc()->getAvailableUndoNames(), undos);
    EXPECT_NE(doc()->undoRefusal().find("Float"), std::string::npos) << doc()->undoRefusal();
    // The step in the way is named, as for an undo refused for it -- what
    // an edit's Cancel asks about (docs/MultiViewEdit.md sec 12.11)
    const auto inTheWay = doc()->stepsInTheWay();
    ASSERT_EQ(inTheWay.size(), 1u) << doc()->undoRefusal();
    EXPECT_EQ(inTheWay[0].id, stepNamed(doc(), "f2"));
    // The newer one alone is fine, as before.
    ASSERT_TRUE(doc()->undoLogged(std::vector<int64_t> {f3}));
    EXPECT_TRUE(doc()->stepsInTheWay().empty());
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 4.5);
    EXPECT_EQ(log().store().transactions().back().inverts, f3);

    // An object made and edited since is unmade with its edit, where the
    // row that made it is refused alone.
    doc()->openTransaction("make B");
    auto b = make("B");
    doc()->commitTransaction();
    const int64_t makeSeq = lastSeq();
    const int64_t editSeq = step("edit B", [&]() { b->Integer.setValue(9); });
    EXPECT_FALSE(doc()->undoLogged(makeSeq));
    ASSERT_TRUE(doc()->undoLogged(std::vector<int64_t> {makeSeq, editSeq}));
    EXPECT_FALSE(doc()->getObject("B"));
    ASSERT_TRUE(doc()->undo());
    b = static_cast<App::FeatureTest*>(doc()->getObject("B"));
    ASSERT_TRUE(b);
    EXPECT_EQ(b->Integer.getValue(), 9);

    // Made and removed, both undone: the removal first, which needs the
    // object gone, then the making, which needs it there.
    doc()->openTransaction("make C");
    make("C");
    doc()->commitTransaction();
    const int64_t makeC = lastSeq();
    const int64_t removeC = step("remove C", [&]() { doc()->removeObject("C"); });
    ASSERT_TRUE(doc()->undoLogged(std::vector<int64_t> {makeC, removeC}));
    EXPECT_FALSE(doc()->getObject("C"));

    // The row that made D, with D removed since by a row that is not of
    // the set: refused by the log alone, before the newer row of the set is
    // taken back, and the redo steps stay.
    doc()->openTransaction("make D");
    make("D");
    doc()->commitTransaction();
    const int64_t makeD = lastSeq();
    step("remove D", [&]() { doc()->removeObject("D"); });
    const int64_t lateSeq = step("int late", [&]() { a->Integer.setValue(7); });
    step("string", [&]() { a->String.setValue("s"); });
    ASSERT_TRUE(doc()->undo());
    ASSERT_EQ(doc()->getAvailableRedos(), 1);
    rows = log().store().transactions().size();
    undos = doc()->getAvailableUndoNames();
    EXPECT_FALSE(doc()->undoLogged(std::vector<int64_t> {makeD, lateSeq}));
    EXPECT_NE(doc()->undoRefusal().find("was changed since"), std::string::npos)
        << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 7);
    EXPECT_EQ(log().store().transactions().size(), rows);
    EXPECT_EQ(doc()->getAvailableUndoNames(), undos);
    EXPECT_EQ(doc()->getAvailableRedos(), 1);
    EXPECT_FALSE(doc()->hasPendingTransaction());
}

TEST_F(TransactionLogTest, severalRowsRefusedLateArePutBack)
{
    // Sec 33.13: what only the document can say against a row is asked once
    // the newer rows of the set are taken back. A view provider's change
    // whose object was removed since is such a row -- the removal wrote
    // nothing under the view property's name, so the log alone has nothing
    // against it. Refused there, the newer rows are put back: nothing moved,
    // no row, and the redo steps as they were.
    std::map<const App::DocumentObject*, TxnLogFakeView*> views;
    App::Document::setViewResolver([&views](const App::DocumentObject* obj) {
        auto it = views.find(obj);
        return it == views.end() ? nullptr : static_cast<App::PropertyContainer*>(it->second);
    });
    const bool viewTxn = App::DocumentParams::getViewObjectTransaction();
    App::DocumentParams::setViewObjectTransaction(true);
    struct Reset
    {
        bool viewTxn;
        ~Reset()
        {
            App::Document::setViewResolver({});
            App::DocumentParams::setViewObjectTransaction(viewTxn);
        }
    } reset {viewTxn};

    doc()->openTransaction("create");
    auto a = make("A");
    auto v = make("V");
    doc()->commitTransaction();
    TxnLogFakeView view;
    view.owner = v;
    views[v] = &view;
    auto lastSeq = [&]() {
        const auto rows = log().store().transactions();
        for (auto it = rows.rbegin(); it != rows.rend(); ++it) {
            if (it->kind != "recompute")
                return it->seq;
        }
        return int64_t(0);
    };

    doc()->openTransaction("shade");
    view.Shade.setValue(5);
    doc()->commitTransaction();
    const int64_t shadeSeq = lastSeq();
    doc()->openTransaction("remove V");
    views.erase(v);
    doc()->removeObject("V");
    doc()->commitTransaction();
    doc()->openTransaction("int late");
    a->Integer.setValue(7);
    doc()->commitTransaction();
    const int64_t lateSeq = lastSeq();
    doc()->openTransaction("string");
    a->String.setValue("s");
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());
    ASSERT_EQ(doc()->getAvailableRedos(), 1);

    const auto rows = log().store().transactions().size();
    const auto undos = doc()->getAvailableUndoNames();
    int aborted = 0;
    auto conn = doc()->signalAbortTransaction.connect([&aborted](const App::Document&) {
        ++aborted;
    });
    EXPECT_FALSE(doc()->undoLogged(std::vector<int64_t> {shadeSeq, lateSeq}));
    conn.disconnect();
    EXPECT_NE(doc()->undoRefusal().find("is gone"), std::string::npos) << doc()->undoRefusal();
    // The newer row was taken back, and put back
    EXPECT_EQ(aborted, 1);
    EXPECT_EQ(a->Integer.getValue(), 7);
    EXPECT_EQ(log().store().transactions().size(), rows);
    EXPECT_EQ(doc()->getAvailableUndoNames(), undos);
    EXPECT_EQ(doc()->getAvailableRedos(), 1);
    EXPECT_FALSE(doc()->hasPendingTransaction());
    // And alone it goes, as before
    ASSERT_TRUE(doc()->undoLogged(lateSeq));
    EXPECT_NE(a->Integer.getValue(), 7);
}

TEST_F(TransactionLogTest, coldUndoReachesViewProviders)
{
    // Sec 24.9: a view provider's change is logged under its object's id,
    // and a cold undo applies it through the resolver the Gui registers.
    std::map<const App::DocumentObject*, TxnLogFakeView*> views;
    App::Document::setViewResolver([&views](const App::DocumentObject* obj) {
        auto it = views.find(obj);
        return it == views.end() ? nullptr : static_cast<App::PropertyContainer*>(it->second);
    });
    // View state is undo state only under ViewObjectTransaction: without
    // it a view provider's change opens no transaction of its own.
    const bool viewTxn = App::DocumentParams::getViewObjectTransaction();
    App::DocumentParams::setViewObjectTransaction(true);
    struct Reset
    {
        bool viewTxn;
        ~Reset()
        {
            App::Document::setViewResolver({});
            App::DocumentParams::setViewObjectTransaction(viewTxn);
        }
    } reset {viewTxn};

    doc()->setMaxUndoStackSize(1);
    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    TxnLogFakeView view;
    view.owner = a;
    views[a] = &view;

    doc()->openTransaction("shade");
    view.Shade.setValue(5);
    doc()->commitTransaction();
    auto& store = log().store();
    const auto shadeRow = store.transactions().back();
    ASSERT_EQ(shadeRow.name, "shade");
    auto ops = store.ops(shadeRow.seq);
    ASSERT_EQ(ops.size(), 1u);
    EXPECT_EQ(ops[0].ckind, "view");
    EXPECT_EQ(ops[0].cid, a->getID());
    EXPECT_EQ(ops[0].prop, "Shade");

    for (int i = 1; i <= 2; ++i) {
        doc()->openTransaction("edit");
        a->Integer.setValue(i);
        doc()->commitTransaction();
    }
    ASSERT_TRUE(doc()->undo());
    ASSERT_TRUE(doc()->undo());   // cold
    EXPECT_EQ(view.Shade.getValue(), 5);
    ASSERT_TRUE(doc()->undo());   // cold: the view provider's change
    EXPECT_EQ(view.Shade.getValue(), 0);
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(view.Shade.getValue(), 5);

    // Selective undo of the view change once it is not the tip.
    doc()->openTransaction("edit");
    a->Integer.setValue(7);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undoLogged(shadeRow.seq));
    EXPECT_EQ(view.Shade.getValue(), 0);
    EXPECT_EQ(a->Integer.getValue(), 7);
}

TEST_F(TransactionLogTest, aRestorePutsBackWhatAViewHoldsOfItsOwnersValue)
{
    // docs/ShapeAppearanceDesign.md sec 13.4 Q4: a restore to a version
    // leaves a view provider's values as they are unless
    // ViewObjectTransaction is set (sec 24.9) -- but not one that is part
    // of a value its object holds, which comes back with the object's.
    std::map<const App::DocumentObject*, TxnLogFakeView*> views;
    App::Document::setViewResolver([&views](const App::DocumentObject* obj) {
        auto it = views.find(obj);
        return it == views.end() ? nullptr : static_cast<App::PropertyContainer*>(it->second);
    });
    const bool viewTxn = App::DocumentParams::getViewObjectTransaction();
    App::DocumentParams::setViewObjectTransaction(false);
    struct Reset
    {
        bool viewTxn;
        ~Reset()
        {
            App::Document::setViewResolver({});
            App::DocumentParams::setViewObjectTransaction(viewTxn);
        }
    } reset {viewTxn};

    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    TxnLogFakeView view;
    view.owner = a;
    views[a] = &view;

    doc()->openTransaction("paint");
    a->Integer.setValue(1);
    view.Paint.setValue(3);
    view.Shade.setValue(5);
    doc()->commitTransaction();
    ASSERT_EQ(doc()->snapshotToLog(), 1);

    doc()->openTransaction("again");
    a->Integer.setValue(2);
    view.Paint.setValue(4);
    view.Shade.setValue(6);
    doc()->commitTransaction();

    ASSERT_TRUE(doc()->restoreVersion(1));
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_EQ(view.Paint.getValue(), 3);   // the owner's: with it
    EXPECT_EQ(view.Shade.getValue(), 6);   // the view's own: left
}

TEST_F(TransactionLogTest, viewChangesAreLoggedWhateverTheSetting)
{
    // Sec 24.10: with the log on, a view provider's saved property is
    // document data -- recorded with ViewObjectTransaction off, in an
    // implicit transaction of its own when none is open -- except while
    // A WriteScope of ViewFit says the Gui is only fitting view state to the model.
    std::map<const App::DocumentObject*, TxnLogFakeView*> views;
    App::Document::setViewResolver([&views](const App::DocumentObject* obj) {
        auto it = views.find(obj);
        return it == views.end() ? nullptr : static_cast<App::PropertyContainer*>(it->second);
    });
    const bool viewTxn = App::DocumentParams::getViewObjectTransaction();
    App::DocumentParams::setViewObjectTransaction(false);
    struct Reset
    {
        bool viewTxn;
        ~Reset()
        {
            App::Document::setViewResolver({});
            App::DocumentParams::setViewObjectTransaction(viewTxn);
        }
    } reset {viewTxn};

    doc()->openTransaction("create");
    auto a = make("A");
    doc()->commitTransaction();
    TxnLogFakeView view;
    view.owner = a;
    views[a] = &view;
    auto& store = log().store();
    const size_t rows = store.transactions().size();

    view.Shade.setValue(3);   // no transaction open, the setting off
    EXPECT_TRUE(doc()->hasPendingTransaction());
    doc()->commitTransaction();
    auto txns = store.transactions();
    ASSERT_EQ(txns.size(), rows + 1);
    EXPECT_EQ(txns.back().kind, "implicit");
    auto ops = store.ops(txns.back().seq);
    ASSERT_EQ(ops.size(), 1u);
    EXPECT_EQ(ops[0].ckind, "view");
    EXPECT_EQ(ops[0].prop, "Shade");
    // One undo takes the implicit step with the user's step it followed
    // (sec 33.4): the shade, and the object the step made.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(view.Shade.getValue(), 0);
    EXPECT_EQ(doc()->getObject("A"), nullptr);
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(doc()->getObject("A"), a);
    EXPECT_EQ(view.Shade.getValue(), 3);

    {
        App::WriteScope derived(App::WriteCause::ViewFit);
        view.Shade.setValue(4);
    }
    EXPECT_FALSE(doc()->hasPendingTransaction());
    // A row for each step taken: two undone, two redone.
    EXPECT_EQ(store.transactions().size(), rows + 5);
}

TEST_F(TransactionLogTest, pythonObjectValuesAreCapturedOnTheMainThread)
{
    // Sec 24.10: a Proxy's value is pickled through the interpreter; the
    // copy the undo system took has no container, and its Save must not
    // need one, nor run on the worker.
    doc()->openTransaction("create");
    auto obj = doc()->addObject("App::FeaturePython", "FP");
    doc()->commitTransaction();
    ASSERT_TRUE(obj);
    auto proxy = dynamic_cast<App::PropertyPythonObject*>(obj->getPropertyByName("Proxy"));
    ASSERT_TRUE(proxy);
    for (const char* cls : {"First", "Second"}) {
        doc()->openTransaction(cls);
        {
            Base::PyGILStateLocker lock;
            Base::Interpreter().runString(
                (std::string("class ") + cls + ":\n    pass\n").c_str());
            proxy->setValue(Base::Interpreter().runStringObject((std::string(cls) + "()").c_str()));
        }
        doc()->commitTransaction();
    }
    log().resolvePending();
    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_GE(txns.size(), 2u);
    bool found = false;
    for (auto& o : store.ops(txns.back().seq)) {
        if (o.prop != "Proxy")
            continue;
        found = true;
        App::CapturedValue before;
        ASSERT_TRUE(log().readValue(o.vbefore, before));
        EXPECT_NE(before.fragment.find("First"), std::string::npos) << before.fragment;
    }
    EXPECT_TRUE(found);
}

TEST_F(TransactionLogTest, recomputeRecordSurvivesARemovalWithUndoOff)
{
    // With undo off the commit at the end of a recompute deletes its
    // implicit transaction, and with it an object the recompute removed;
    // the recompute record was read from the recomputed objects after that
    // commit, a use-after-free the CAM suite crashed on with the log on.
    doc()->setUndoMode(0);
    {
        Base::PyGILStateLocker lock;
        Base::Interpreter().runString("class TxnLogRemover:\n"
                                      "    def execute(self, obj):\n"
                                      "        d = obj.Document\n"
                                      "        if d.getObject('Temp'):\n"
                                      "            d.removeObject('Temp')\n");
    }
    auto temp = make("Temp");
    auto remover = doc()->addObject("App::FeaturePython", "Remover");
    ASSERT_TRUE(temp && remover);
    {
        Base::PyGILStateLocker lock;
        auto proxy = dynamic_cast<App::PropertyPythonObject*>(remover->getPropertyByName("Proxy"));
        ASSERT_TRUE(proxy);
        proxy->setValue(Base::Interpreter().runStringObject("TxnLogRemover()"));
    }
    doc()->commitTransaction();
    remover->touch();
    temp->touch();
    const std::string removerId = "{\"id\":" + std::to_string(remover->getID()) + ",";
    doc()->recompute();
    EXPECT_FALSE(doc()->getObject("Temp"));
    // The record is written and names what was recomputed; the removal,
    // which a recompute defers past its end, is logged after it.
    auto& store = log().store();
    bool record = false, removal = false;
    for (auto& t : store.transactions()) {
        if (t.kind == "recompute" && t.script.find(removerId) != std::string::npos)
            record = true;
        for (auto& o : store.ops(t.seq)) {
            if (o.op == "remove" && o.cname == "Temp")
                removal = record;
        }
    }
    EXPECT_TRUE(record);
    EXPECT_TRUE(removal);
}

TEST_F(TransactionLogTest, recomputeRecordSurvivesAnObserverRemovingWithUndoOff)
{
    // An observer of signalRecomputed may delete what was recomputed -- with
    // undo off, at once -- and the record was read after it ran: the use
    // after free CAMTests.TestPathHelix crashed on with the log on, where a
    // Python observer clears the document (docs/TransactionLogJournal.md sec 24.12).
    doc()->setUndoMode(0);
    auto temp = make("Temp");
    ASSERT_TRUE(temp);
    doc()->commitTransaction();
    auto connection = doc()->signalRecomputed.connect(
        [](const App::Document& d, const std::vector<App::DocumentObject*>&) {
            auto& owner = const_cast<App::Document&>(d);
            if (owner.getObject("Temp"))
                owner.removeObject("Temp");
        });
    temp->touch();
    const std::string tempId = "{\"id\":" + std::to_string(temp->getID()) + ",";
    doc()->recompute();
    connection.disconnect();
    EXPECT_FALSE(doc()->getObject("Temp"));
    bool record = false;
    for (auto& t : log().store().transactions()) {
        if (t.kind == "recompute" && t.script.find(tempId) != std::string::npos)
            record = true;
    }
    EXPECT_TRUE(record);
}

TEST_F(TransactionLogTest, implicitTransactionClosesWhenUndoModeChanges)
{
    // Writes made with undo off open an implicit transaction for the log.
    // Turning undo on before it closed made them an undo step the user never
    // had: one create and one rename became two steps in
    // OmniControl.test_documentReachOfEditOps (docs/TransactionLogJournal.md sec
    // 24.13). The mode change closes it under the mode it was opened in.
    doc()->setUndoMode(0);
    auto obj = make("Obj");
    ASSERT_TRUE(obj);
    EXPECT_TRUE(doc()->hasPendingTransaction());
    doc()->setUndoMode(1);
    EXPECT_FALSE(doc()->hasPendingTransaction());
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
    auto txns = log().store().transactions();
    ASSERT_FALSE(txns.empty());
    EXPECT_EQ(txns.back().kind, "implicit");

    doc()->openTransaction("Rename");
    obj->Integer.setValue(3);
    doc()->commitTransaction();
    EXPECT_EQ(doc()->getAvailableUndos(), 1);
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
    EXPECT_TRUE(doc()->getObject("Obj"));

    // And the other way: an implicit step opened with undo on is one, and
    // turning undo off clears it with the rest.
    obj->Integer.setValue(4);
    EXPECT_TRUE(doc()->hasPendingTransaction());
    doc()->setUndoMode(0);
    EXPECT_FALSE(doc()->hasPendingTransaction());
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
}

TEST_F(TransactionLogTest, implicitTransactionIsNotMirroredIntoTheActiveDocument)
{
    // A bare write on a document that is not the active one mirrored its
    // implicit transaction into the active document as "-> <implicit>",
    // which was not implicit and so never closed with it: an empty step in
    // someone else's undo list (DocumentObserverCases.testDocument,
    // docs/TransactionLogJournal.md sec 24.13).
    auto obj = make("Obj");
    ASSERT_TRUE(obj);
    doc()->commitTransaction();
    std::string otherName = App::GetApplication().getUniqueDocumentName("txnother");
    auto other = App::GetApplication().newDocument(otherName.c_str(), "testUser");
    other->setUndoMode(1);
    App::GetApplication().setActiveDocument(other);
    ASSERT_EQ(App::GetApplication().getActiveDocument(), other);

    obj->Integer.setValue(7);
    EXPECT_TRUE(doc()->hasPendingTransaction());
    EXPECT_FALSE(other->hasPendingTransaction());
    App::GetApplication().commitImplicitTransactions();
    EXPECT_FALSE(doc()->hasPendingTransaction());
    EXPECT_FALSE(other->hasPendingTransaction());
    EXPECT_EQ(other->getAvailableUndos(), 0);
    App::GetApplication().closeDocument(otherName.c_str());
}

TEST_F(TransactionLogTest, commitWritesItsAfterValuesAndKeepsTheCopy)
{
    // sec 25.4: every commit's after values are copied and written with it,
    // and the copy of a set property is what the next write's undo record
    // takes instead of copying again.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    EXPECT_EQ(log().pendingCount(), 0u);

    doc()->openTransaction("first");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    EXPECT_EQ(log().pendingCount(), 0u);
    // The set's after copy is kept for the next write.
    EXPECT_EQ(App::TransactionCopyCache::size(), 1u);

    doc()->openTransaction("second");
    obj->Integer.setValue(2);
    EXPECT_EQ(App::TransactionCopyCache::size(), 0u);   // taken by the undo record
    doc()->commitTransaction();

    auto& store = log().store();
    auto txns = store.transactions();
    ASSERT_EQ(txns.size(), 3u);
    auto first = store.ops(txns[1].seq);
    auto second = store.ops(txns[2].seq);
    ASSERT_EQ(first.size(), 1u);
    ASSERT_EQ(second.size(), 1u);
    EXPECT_EQ(first[0].vafter.size(), 40u);
    EXPECT_EQ(second[0].vafter.size(), 40u);
    // The adopted copy is the first commit's after: the same value.
    EXPECT_EQ(second[0].vbefore, first[0].vafter);
    App::CapturedValue v;
    ASSERT_TRUE(log().readValue(second[0].vafter, v));
    EXPECT_NE(v.fragment.find("value=\"2\""), std::string::npos) << v.fragment;

    // Undo restores from the adopted copy.
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 1);
    EXPECT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 2);

    // A write nothing records drops the kept copy (NoModify: no
    // transaction opens for it).
    doc()->openTransaction("third");
    obj->Integer.setValue(3);
    doc()->commitTransaction();
    EXPECT_EQ(App::TransactionCopyCache::size(), 1u);
    obj->Integer.setStatus(App::Property::NoModify, true);
    obj->Integer.setValue(4);
    obj->Integer.setStatus(App::Property::NoModify, false);
    EXPECT_FALSE(doc()->hasPendingTransaction());
    EXPECT_EQ(App::TransactionCopyCache::size(), 0u);
}

TEST_F(TransactionLogTest, blobStoreRecoversALeftoverDirectory)
{
    // docs/TransactionLogJournal.md sec 25.2 item 5: what a crashed session left in
    // its blob directory is taken over -- the newest complete generation of
    // each segment, never one the crash cut short -- and handed back by hash.
    auto& source = doc()->getFileBlobManager();
    const std::string a(6000, 'a'), b(7000, 'b'), c(8000, 'c'), d(9000, 'd');
    auto ha = source.adoptBytes(a, "bin");
    auto hb = source.adoptBytes(b, "bin");
    source.flush();
    const std::string from = doc()->TransientDir.getStrValue() + "/blobs";
    auto readFile = [](const std::string& path) {
        Base::ifstream in(Base::FileInfo(path), std::ios::binary);
        return std::string(std::istreambuf_iterator<char>(in), {});
    };
    auto writeFile = [](const std::string& path, const std::string& bytes) {
        Base::ofstream out(Base::FileInfo(path), std::ios::binary);
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    };
    ASSERT_TRUE(Base::FileInfo(from + "/seg-1.1").exists());
    const std::string first = readFile(from + "/seg-1.1");
    auto hc = source.adoptBytes(c, "bin");
    source.flush();   // seg-1.2: a, b and c
    ASSERT_TRUE(Base::FileInfo(from + "/seg-1.2").exists());
    const std::string second = readFile(from + "/seg-1.2");

    std::string otherName = App::GetApplication().getUniqueDocumentName("txnrecover");
    auto other = App::GetApplication().newDocument(otherName.c_str(), "testUser");
    const std::string to = other->TransientDir.getStrValue() + "/blobs";
    Base::FileInfo(to).createDirectory();
    // The crash left both generations, a segment cut short, and a loose file.
    writeFile(to + "/seg-1.1", first);
    writeFile(to + "/seg-1.2", second);
    writeFile(to + "/seg-2.1", second.substr(0, second.size() / 2));
    writeFile(to + "/loose.dat", d);

    auto& target = other->getFileBlobManager();
    EXPECT_EQ(target.recoverStore(), 4u);
    EXPECT_FALSE(Base::FileInfo(to + "/seg-1.1").exists());   // superseded
    EXPECT_FALSE(Base::FileInfo(to + "/seg-2.1").exists());   // incomplete
    EXPECT_TRUE(Base::FileInfo(to + "/seg-1.2").exists());
    for (const std::string* bytes : {&a, &b, &c, &d}) {
        auto blob = target.recovered(App::FileBlobManager::hashBytes(*bytes));
        ASSERT_TRUE(blob);
        std::string back;
        ASSERT_TRUE(blob->read(back));
        EXPECT_EQ(back, *bytes);
    }
    EXPECT_FALSE(target.recovered(App::FileBlobManager::hashBytes("nothing")));
    target.endRecovery();
    App::GetApplication().closeDocument(otherName.c_str());
}

TEST_F(TransactionLogTest, recoversACrashedSessionFromItsLog)
{
    // docs/TransactionLogJournal.md sec 25: the transient directory a crashed
    // session leaves is enough to rebuild its document -- the newest version
    // with the log's tail replayed over it -- and the history carries on.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    obj->String.setValue("anchored");
    doc()->commitTransaction();
    ASSERT_GT(doc()->snapshotToLog(), 0);   // the anchor

    doc()->openTransaction("set");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    doc()->openTransaction("second");
    auto second = make("Second");
    second->addDynamicProperty("App::PropertyString", "Note", "Recovery");
    static_cast<App::PropertyString*>(second->getPropertyByName("Note"))->setValue("tail");
    second->Float.setValue(2.5);
    doc()->commitTransaction();
    doc()->openTransaction("gone");
    make("Gone");
    doc()->commitTransaction();
    doc()->openTransaction("remove");
    doc()->removeObject("Gone");
    doc()->commitTransaction();
    doc()->openTransaction("undone");
    obj->Integer.setValue(99);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());
    ASSERT_EQ(obj->Integer.getValue(), 2);
    log().flush();
    const auto undoNames = doc()->getAvailableUndoNames();
    const auto redoNames = doc()->getAvailableRedoNames();

    // The crash: the directory as it stands, with nothing closed.
    const std::string crashed = tmp() + "txnlog-crashed";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = doc()->TransientDir.getStrValue() + "/" + sub;
        const std::string to = crashed + "/" + sub;
        Base::FileInfo(to).createDirectories();
        if (!Base::FileInfo(from).isDir())
            continue;
        for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
            if (file.isFile())
                file.copyTo((to + "/" + file.fileName()).c_str());
        }
    }

    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    const std::string name = recovered->getName();
    EXPECT_FALSE(Base::FileInfo(crashed).exists());
    auto robj = dynamic_cast<App::FeatureTest*>(recovered->getObject("Obj"));
    auto rsecond = dynamic_cast<App::FeatureTest*>(recovered->getObject("Second"));
    ASSERT_TRUE(robj);
    ASSERT_TRUE(rsecond);
    EXPECT_FALSE(recovered->getObject("Gone"));
    EXPECT_EQ(robj->getID(), obj->getID());
    EXPECT_EQ(rsecond->getID(), second->getID());
    EXPECT_EQ(robj->Integer.getValue(), 2);
    EXPECT_STREQ(robj->String.getValue(), "anchored");
    EXPECT_DOUBLE_EQ(rsecond->Float.getValue(), 2.5);
    auto note = dynamic_cast<App::PropertyString*>(rsecond->getPropertyByName("Note"));
    ASSERT_TRUE(note);
    EXPECT_STREQ(note->getValue(), "tail");

    // The history carries on: the stacks the session had, as cold steps.
    EXPECT_EQ(recovered->getAvailableUndoNames(), undoNames);
    EXPECT_EQ(recovered->getAvailableRedoNames(), redoNames);
    EXPECT_TRUE(recovered->redo());
    EXPECT_EQ(robj->Integer.getValue(), 99);
    EXPECT_TRUE(recovered->undo());
    EXPECT_TRUE(recovered->undo());   // "remove": Gone comes back
    EXPECT_TRUE(recovered->getObject("Gone"));
    bool record = false;
    for (auto& t : recovered->getTransactionLog()->store().transactions()) {
        if (t.kind == "recover")
            record = true;
    }
    EXPECT_TRUE(record);
    App::GetApplication().closeDocument(name.c_str());
}

// sec 37.7 item 6: a recovery that cannot take the WAL over with the database
// takes neither, and leaves the crashed session's directory whole for another
// try.
TEST_F(TransactionLogTest, aRecoveryThatCannotTakeTheWalLeavesTheLogWhole)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    log().flush();
    const std::string crashed = tmp() + "txnlog-crashed-wal";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    const std::string from = doc()->TransientDir.getStrValue() + "/history";
    Base::FileInfo(crashed + "/history").createDirectories();
    Base::FileInfo(crashed + "/blobs").createDirectories();
    // Handed over as soon as it is made: the skips below leave the case
    // before its end, and the folder stayed on Windows, where the second
    // always skips (g1pro, 2026-11-29)
    removeAtEnd(crashed);
    for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
        if (file.isFile())
            file.copyTo((crashed + "/history/" + file.fileName()).c_str());
    }
    const std::string oldLog = crashed + "/history/log.db";
    if (!Base::FileInfo(oldLog + "-wal").exists())
        GTEST_SKIP() << "no WAL beside the copied log";
#ifdef _WIN32
    // The case is made by unlinking the open WAL below, which Windows refuses
    // ("being used by another process").
    GTEST_SKIP() << "an open WAL cannot be unlinked on Windows";
#endif

    auto other = App::GetApplication().newDocument("RecoverInto", "RecoverInto");
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    ASSERT_TRUE(other->getTransactionLog());
    // In the way of the WAL: a directory, which neither a rename nor a copy
    // replaces.
    const std::string newLog = other->getTransactionLog()->path();
    // Its own WAL is open: unlinked, the connection keeps writing it.
    std::filesystem::remove(newLog + "-wal");
    std::filesystem::create_directories(newLog + "-wal/blocked");
    ASSERT_TRUE(Base::FileInfo(newLog + "-wal").isDir());
    // Refused, or -- the store opened again where the WAL cannot be --
    // thrown; either way nothing of the crashed session's is gone.
    bool recovered = true;
    try {
        recovered = other->recoverFromLog(crashed);
    }
    catch (const Base::Exception&) {
        recovered = false;
    }
    EXPECT_FALSE(recovered);
    EXPECT_TRUE(Base::FileInfo(oldLog).exists());
    EXPECT_TRUE(Base::FileInfo(oldLog + "-wal").exists());
    App::GetApplication().closeDocument(otherName.c_str());
    std::filesystem::remove_all(newLog + "-wal");

    // Another try, nothing in the way, takes it over whole.
    auto again = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(again);
    auto robj = dynamic_cast<App::FeatureTest*>(again->getObject("Obj"));
    ASSERT_TRUE(robj);
    EXPECT_EQ(robj->Integer.getValue(), 7);
    App::GetApplication().closeDocument(again->getName());
}

// Register 857: the same for the blobs. A blob file that neither moves nor
// copies was passed over, the recovery called good, and the crashed session's
// directory deleted with the only copy of it.
TEST_F(TransactionLogTest, aRecoveryThatCannotTakeABlobLeavesTheLogWhole)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    log().flush();
    const std::string crashed = tmp() + "txnlog-crashed-blob";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    const std::string from = doc()->TransientDir.getStrValue() + "/history";
    Base::FileInfo(crashed + "/history").createDirectories();
    Base::FileInfo(crashed + "/blobs").createDirectories();
    removeAtEnd(crashed);
    for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
        if (file.isFile())
            ASSERT_TRUE(file.copyTo((crashed + "/history/" + file.fileName()).c_str()));
    }
    const std::string oldLog = crashed + "/history/log.db";
    ASSERT_TRUE(Base::FileInfo(oldLog).exists());
    const std::vector<std::string> blobs = {"first", "second", "third"};
    for (const auto& name : blobs)
        std::ofstream(crashed + "/blobs/" + name) << "content of " << name;

    auto other = App::GetApplication().newDocument("RecoverBlobs", "RecoverBlobs");
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    ASSERT_TRUE(other->getTransactionLog());
    // In the way of one: a directory, which neither a rename nor a copy
    // replaces.
    const std::string inTheWay = other->TransientDir.getStrValue() + "/blobs/second";
    std::filesystem::create_directories(inTheWay + "/blocked");
    bool recovered = true;
    try {
        recovered = other->recoverFromLog(crashed);
    }
    catch (const Base::Exception&) {
        recovered = false;
    }
    EXPECT_FALSE(recovered);
    EXPECT_TRUE(Base::FileInfo(oldLog).exists());
    for (const auto& name : blobs) {
        std::ifstream in(crashed + "/blobs/" + name);
        std::string content;
        std::getline(in, content);
        EXPECT_EQ(content, "content of " + name);
    }
    App::GetApplication().closeDocument(otherName.c_str());

    // Another try, nothing in the way, takes it over whole.
    auto again = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(again);
    auto robj = dynamic_cast<App::FeatureTest*>(again->getObject("Obj"));
    ASSERT_TRUE(robj);
    EXPECT_EQ(robj->Integer.getValue(), 7);
    EXPECT_FALSE(Base::FileInfo(crashed).exists());
    App::GetApplication().closeDocument(again->getName());
}

#ifndef _WIN32
// ... but one that cannot be read at all is no reason to refuse the rest: what
// is there is recovered, and the directory stays, with the blob in it.
TEST_F(TransactionLogTest, aRecoveryKeepsTheDirectoryOfABlobItCannotRead)
{
    if (geteuid() == 0)
        GTEST_SKIP() << "root reads every file";
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    log().flush();
    const std::string crashed = tmp() + "txnlog-crashed-unreadable";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    const std::string from = doc()->TransientDir.getStrValue() + "/history";
    Base::FileInfo(crashed + "/history").createDirectories();
    Base::FileInfo(crashed + "/blobs").createDirectories();
    removeAtEnd(crashed);
    for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
        if (file.isFile())
            ASSERT_TRUE(file.copyTo((crashed + "/history/" + file.fileName()).c_str()));
    }
    const std::string blob = crashed + "/blobs/unreadable";
    std::ofstream(blob) << "content";
    // A folder that lets nothing out of it, so the rename fails, and a file
    // that cannot be read, so the copy does.
    std::filesystem::permissions(blob, std::filesystem::perms::none);
    std::filesystem::permissions(crashed + "/blobs", std::filesystem::perms::owner_read
                                 | std::filesystem::perms::owner_exec);
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    std::filesystem::permissions(crashed + "/blobs", std::filesystem::perms::owner_all);
    ASSERT_TRUE(recovered);
    auto robj = dynamic_cast<App::FeatureTest*>(recovered->getObject("Obj"));
    ASSERT_TRUE(robj);
    EXPECT_EQ(robj->Integer.getValue(), 7);
    EXPECT_TRUE(Base::FileInfo(blob).exists());
    App::GetApplication().closeDocument(recovered->getName());
}
#endif

namespace
{
/// `sql` run on the database at `path` by a connection of its own.
void rawSql(const std::string& path, const char* sql)
{
    sqlite3* db = nullptr;
    ASSERT_EQ(sqlite3_open(path.c_str(), &db), SQLITE_OK);
    char* err = nullptr;
    const int rc = sqlite3_exec(db, sql, nullptr, nullptr, &err);
    EXPECT_EQ(rc, SQLITE_OK) << (err ? err : "") << " in " << sql;
    sqlite3_free(err);
    sqlite3_close(db);
}

int rawInt(const std::string& path, const char* sql)
{
    sqlite3* db = nullptr;
    if (sqlite3_open(path.c_str(), &db) != SQLITE_OK)
        return -1;
    sqlite3_stmt* s = nullptr;
    int v = -1;
    if (sqlite3_prepare_v2(db, sql, -1, &s, nullptr) == SQLITE_OK && sqlite3_step(s) == SQLITE_ROW)
        v = sqlite3_column_int(s, 0);
    sqlite3_finalize(s);
    sqlite3_close(db);
    return v;
}

/** A store as the log wrote it on 2026-09-28, when the layout settled
 * without a version (docs/TransactionLogJournal.md sec 27.55): one row on main,
 * one session by its user's name.
 */
std::string makeSettledStore(const char* name)
{
    const std::string path = Base::FileInfo::getTempFileName(name) + ".db";
    rawSql(path,
           "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
           "CREATE TABLE txn(seq INTEGER PRIMARY KEY, parent INTEGER, id INTEGER,"
           " kind TEXT, origin TEXT, name TEXT, time REAL, script TEXT, session INTEGER,"
           " inverts INTEGER DEFAULT 0, branch INTEGER DEFAULT 1);"
           "CREATE TABLE environment(id INTEGER PRIMARY KEY, json TEXT UNIQUE);"
           "CREATE TABLE session(id INTEGER PRIMARY KEY, env INTEGER, user TEXT,"
           " host TEXT, opened REAL, closed REAL);"
           "CREATE TABLE op(txn INTEGER, idx INTEGER, op TEXT, ckind TEXT,"
           " cid INTEGER, cname TEXT, ctype TEXT, prop TEXT, ptype TEXT, meta TEXT,"
           " vbefore TEXT, vafter TEXT, derived INTEGER, PRIMARY KEY(txn, idx));"
           "CREATE TABLE version(num INTEGER PRIMARY KEY, uuid TEXT, branch INTEGER,"
           " kind TEXT, name TEXT, seq INTEGER, env INTEGER, docxml_hash TEXT, schema INTEGER,"
           " created REAL, manifest BLOB);"
           "CREATE TABLE objname(cid INTEGER PRIMARY KEY, name TEXT UNIQUE);"
           "CREATE TABLE lastgeoid(cid INTEGER PRIMARY KEY, id INTEGER);"
           "CREATE TABLE entity(hash BLOB PRIMARY KEY, kind TEXT, enc TEXT, base BLOB,"
           " tier TEXT, size INTEGER, data BLOB);"
           "CREATE TABLE ref(entity BLOB, target BLOB, role TEXT, name TEXT, seq INTEGER,"
           " PRIMARY KEY(entity, role, name, target)) WITHOUT ROWID;"
           "CREATE TABLE branch(id INTEGER PRIMARY KEY, name TEXT UNIQUE,"
           " from_version INTEGER, from_seq INTEGER, head_seq INTEGER, id_base INTEGER,"
           " last_id INTEGER DEFAULT 0, created REAL, closed REAL);"
           "INSERT INTO meta VALUES('schema','7'),('save_id','abc');"
           "INSERT INTO session VALUES(1,0,'thunder','box',1.0,0);"
           "INSERT INTO session VALUES(2,0,'',NULL,2.0,0);"
           "INSERT INTO txn(seq,parent,id,kind,origin,name,time,script,session)"
           " VALUES(1,0,1,'user','gui','Edit',1.5,'',1);"
           "INSERT INTO branch VALUES(1,'main',0,0,1,0,0,1.0,0);");
    return path;
}

/// What a history in a file holds that a collection would free, and whether
/// it says that something waits for one: read off a copy, the file stays
void expectNothingLeftIn(const std::string& db, const char* where)
{
    const std::string copy = Base::FileInfo::getTempFileName("txnlog-left") + ".db";
    ASSERT_TRUE(Base::FileInfo(db).copyTo(copy.c_str())) << where << ": " << db;
    Base::FileInfo(copy).setPermissions(Base::FileInfo::ReadWrite);
    EXPECT_EQ(rawInt(copy, "SELECT COUNT(*) FROM meta WHERE key='uncollected'"), 0) << where;
    const int before = rawInt(copy, "SELECT COUNT(*) FROM entity");
    EXPECT_GT(before, 0) << where;
    App::TransactionStore::openSQLite(copy)->collect();
    EXPECT_EQ(rawInt(copy, "SELECT COUNT(*) FROM entity"), before) << where;
    Base::FileInfo(copy).deleteFile();
}

/// The history the archive at `path` carries, as whoever opens it gets it
void expectNothingLeftInFile(const std::string& path, const char* where)
{
    App::Document* opened = App::GetApplication().openDocument(path.c_str(), false);
    ASSERT_TRUE(opened) << where;
    auto history =
        Base::freecad_dynamic_cast<App::PropertyHistory>(opened->getPropertyByName("History"));
    ASSERT_TRUE(history) << where;
    expectNothingLeftIn(history->databasePath(), where);
    App::GetApplication().closeDocument(opened->getName());
}
}  // namespace

// Register 1103. A save takes its copy of the store before its own version
// collects what dropped ones left. No file carries any of it, nor the word
// that some waits, which had whoever opened the file read it whole for
// nothing: an archive, a copy, a folder made whole and one brought up to
// date, and a second save with nothing changed.
TEST_F(TransactionLogTest, whatVersionsLeftDoesNotTravelInAFile)
{
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(2);
    int value = 0;
    auto leaveSome = [&]() {
        for (int i = 0; i < 6; ++i)
            editAndVersion(doc(), obj, ++value);
        ASSERT_TRUE(log().store().uncollected());
    };
    const std::string file = tmp() + "txnlog-left.TStd";
    const std::string copy = tmp() + "txnlog-left-copy.TStd";
    const std::string again = tmp() + "txnlog-left-again.TStd";
    const std::string folder = tmp() + "txnlog-left.d";
    for (const auto& path : {file, copy, again, folder})
        removeAtEnd(path);

    leaveSome();
    // with no value of the cache tier for the copy to leave out: it is swept
    // all the same
    EXPECT_EQ(rawInt(log().path(), "SELECT COUNT(*) FROM entity WHERE tier='cache'"), 0);
    ASSERT_TRUE(doc()->saveAs(file.c_str()));
    ASSERT_TRUE(Base::FileInfo(file).copyTo(again.c_str()));
    expectNothingLeftInFile(again, "an archive");
    leaveSome();
    ASSERT_TRUE(doc()->saveCopy(copy.c_str()));
    expectNothingLeftInFile(copy, "a copy");

    std::filesystem::create_directories(std::filesystem::u8path(folder));
    leaveSome();
    ASSERT_TRUE(doc()->saveAs(folder.c_str()));
    expectNothingLeftIn(folder + "/History.db", "a folder, made whole");
    leaveSome();
    ASSERT_TRUE(doc()->save());
    expectNothingLeftIn(folder + "/History.db", "a folder, brought up to date");
    for (int i = 0; i < 4; ++i)
        doc()->snapshotToLog();
    ASSERT_TRUE(doc()->save());
    expectNothingLeftIn(folder + "/History.db", "a folder, nothing changed");
}

namespace
{
/// From here on a collection of the store at `path` fails, as on a full disk:
/// SQLite undoes the whole transaction by itself, not the innermost step of
/// it. What a version's writing deletes is let through (its deltas' refs)
void refuseCollections(const std::string& path)
{
    rawSql(path, "CREATE TRIGGER refuse BEFORE DELETE ON ref WHEN OLD.role<>'base'"
                 " BEGIN SELECT RAISE(ROLLBACK, 'refused by the test'); END;");
}

void allowCollections(const std::string& path)
{
    rawSql(path, "DROP TRIGGER refuse;");
}

/// The last save of the log: its version is there, and its row says which
void expectSaveKeptItsVersion(App::TransactionLog& log)
{
    std::string said;
    for (const auto& row : log.store().transactions()) {
        if (row.kind == "save")
            said = row.script;
    }
    EXPECT_EQ(said.find("\"error\""), std::string::npos) << said;
    const auto versions = log.store().versions();
    ASSERT_FALSE(versions.empty());
    EXPECT_NE(said.find("\"version\":" + std::to_string(versions.back().num) + ","),
              std::string::npos)
        << said << ", the last version " << versions.back().num;
}
}  // namespace

// Register 1103. A collection that fails -- a full disk, a broken page -- is
// not tried again behind every write: each try reads the store whole and says
// an error. It is tried again when some more versions' leavings wait, and
// goes through once it can.
TEST_F(TransactionLogTest, aCollectionThatFailsIsNotTriedAtEveryEdit)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(5);
    log().flush();
    const std::string path = log().path();
    refuseCollections(path);
    App::TransactionStore::collections(true);
    // past the count at which one gives way to nobody, so that it is the
    // failing alone that is counted
    int value = 0;
    for (; value < 72; ++value)
        editAndVersion(doc(), obj, value);
    log().flush();
    ASSERT_EQ(log().store().versions().size(), 5u);
    ASSERT_TRUE(log().store().uncollected());
    ASSERT_EQ(App::TransactionStore::collections(), 0);
    App::TransactionStore::graphWalks(true);
    for (int i = 0; i < 16; ++i, ++value) {
        editAndVersion(doc(), obj, value);
        log().flush();
    }
    const auto walks = App::TransactionStore::graphWalks();
    EXPECT_LE(walks, 3) << "in 16 edits";
    EXPECT_GE(walks, 1) << "never tried again";
    EXPECT_EQ(App::TransactionStore::collections(), 0);
    EXPECT_EQ(log().store().versions().size(), 5u);

    allowCollections(path);
    for (int i = 0; i < 16; ++i, ++value)
        editAndVersion(doc(), obj, value);
    log().flush();
    EXPECT_GE(App::TransactionStore::collections(), 1);
}

// Register 1103. Tidying up never costs what was to be written: a save that
// cannot collect what versions left keeps its own version. In the version's
// transaction the failing took it along, and the row said an error.
TEST_F(TransactionLogTest, aSaveThatCannotCollectKeepsItsVersion)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    {
        KeepVersions keep(2);
        for (int i = 0; i < 6; ++i)
            editAndVersion(doc(), obj, i);
        log().flush();
    }
    ASSERT_TRUE(log().store().uncollected());
    // none for the save itself to evict: what others left is all there is
    KeepVersions keep(50);
    const size_t before = log().store().versions().size();
    refuseCollections(log().path());
    const std::string path = tmp() + "txnlog-save-cannot-collect.TStd";
    removeAtEnd(path);
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    log().flush();
    expectSaveKeptItsVersion(log());
    EXPECT_EQ(log().store().versions().size(), before + 1);
    EXPECT_TRUE(log().store().uncollected());

    // What is left waits for the next that can
    allowCollections(log().path());
    editAndVersion(doc(), obj, 10);
    ASSERT_TRUE(doc()->save());
    log().flush();
    expectSaveKeptItsVersion(log());
    EXPECT_FALSE(log().store().uncollected());
}

// ... and so does one that has versions of its own to evict, as it did from
// before 1103 on.
TEST_F(TransactionLogTest, aSaveThatEvictsAndCannotCollectKeepsItsVersion)
{
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    {
        KeepVersions keep(50);
        for (int i = 0; i < 6; ++i)
            editAndVersion(doc(), obj, i);
        log().flush();
    }
    ASSERT_FALSE(log().store().uncollected());
    KeepVersions keep(2);
    refuseCollections(log().path());
    const std::string path = tmp() + "txnlog-save-cannot-evict.TStd";
    removeAtEnd(path);
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    log().flush();
    expectSaveKeptItsVersion(log());
    EXPECT_EQ(log().store().versions().size(), 2u);
    EXPECT_TRUE(log().store().uncollected());
    allowCollections(log().path());
}

// ... and the file it wrote is whole: it opens with what was saved, with the
// history, and as the version the log has of it.
TEST_F(TransactionLogTest, aSaveThatCannotCollectWritesItsFileWhole)
{
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    KeepVersions keep(2);
    for (int i = 0; i < 6; ++i)
        editAndVersion(doc(), obj, i);
    ASSERT_TRUE(log().store().uncollected());
    // From after the file's copy of the history is made on: the copy would
    // have the refusal in it too, which no full disk does
    bool refused = false;
    auto connection = doc()->signalSaveDocument.connect([&](Base::Writer&) {
        if (refused)
            return;
        log().flush();
        refuseCollections(log().path());
        refused = true;
    });
    const std::string path = tmp() + "txnlog-save-file-whole.TStd";
    const std::string copy = tmp() + "txnlog-save-file-whole-copy.TStd";
    removeAtEnd(path);
    removeAtEnd(copy);
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    connection.disconnect();
    ASSERT_TRUE(refused);
    log().flush();
    EXPECT_TRUE(log().store().uncollected()) << "not refused";
    allowCollections(log().path());
    expectSaveKeptItsVersion(log());
    const int64_t saved = log().store().versions().back().num;

    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));
    App::Document* opened = App::GetApplication().openDocument(copy.c_str(), false);
    ASSERT_TRUE(opened);
    auto theirs = static_cast<App::FeatureTest*>(opened->getObject("Obj"));
    ASSERT_TRUE(theirs);
    EXPECT_EQ(theirs->Integer.getValue(), 5);
    auto olog = opened->getTransactionLog();
    ASSERT_TRUE(olog);
    long edits = 0;
    for (const auto& row : olog->store().transactions())
        edits += row.name == "edit" ? 1 : 0;
    // from the oldest version that travels on
    EXPECT_GE(edits, 1);
    const auto versions = olog->store().versions();
    ASSERT_FALSE(versions.empty());
    EXPECT_EQ(versions.back().num, saved);
    App::GetApplication().closeDocument(opened->getName());
}

TEST_F(TransactionLogTest, aStoreOfTheSettledLayoutIsMigrated)
{
    // docs/TransactionLogJournal.md sec 27.55 (2026-10-19): a store from before the
    // version -- "scanner"'s, "no such column: joined" -- is brought up to
    // date when opened: the columns added since, with their defaults, and a
    // session's user, which was a name, as a row of `user`.
    const std::string path = makeSettledStore("txnlog-settled");
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 0);
    {
        auto store = App::TransactionStore::openSQLite(path);
        App::LogBranch main;
        ASSERT_TRUE(store->findBranch("main", main));
        EXPECT_EQ(main.head, 1);
        EXPECT_EQ(main.joined, 0);
        EXPECT_EQ(main.target, 0);
        EXPECT_EQ(store->branches().size(), 1U);
        EXPECT_EQ(store->getMeta("save_id"), "abc");
        const auto rows = store->transactions(1, 1);
        ASSERT_EQ(rows.size(), 1U);
        EXPECT_EQ(rows.front().name, "Edit");
        EXPECT_EQ(rows.front().ordinal, 0);

        std::map<int64_t, App::LogUser> users;
        for (const auto& u : store->users())
            users[u.id] = u;
        std::map<int64_t, int64_t> userOf;
        for (const auto& s : store->sessions())
            userOf[s.id] = s.user;
        ASSERT_EQ(userOf.size(), 2U);
        ASSERT_TRUE(users.count(userOf[1]));
        EXPECT_EQ(users[userOf[1]].kind, "local");
        EXPECT_EQ(users[userOf[1]].name, "thunder");
        ASSERT_TRUE(users.count(userOf[2]));
        EXPECT_EQ(users[userOf[2]].name, "host");

        // And written on as any store.
        App::LogTransaction t;
        t.parent = 1;
        t.branch = 1;
        t.kind = "user";
        t.name = "More";
        std::vector<App::LogOp> ops;
        EXPECT_GT(store->append(t, ops), 1);
        App::LogKept kept;
        kept.hash = std::string(40, 'a');
        kept.cid = 1;
        kept.prop = "Shape";
        kept.seq = 1;
        EXPECT_TRUE(store->keepValue(kept));
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 4);
    // Opened again: nothing left to do.
    EXPECT_NO_THROW(App::TransactionStore::openSQLite(path));
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aStoreOfScannersLayoutIsMigrated)
{
    // The layout of the user's "scanner" history (saved 2026-10-16, read by
    // its schema only): before `branch.joined`, `keepvalue.kind`/`name`,
    // `user.parent`, `access` and `mergerequest`; no version, no `schema`.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-scanner") + ".db";
    rawSql(path,
           "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
           "CREATE TABLE txn(seq INTEGER PRIMARY KEY, parent INTEGER, id INTEGER,"
           " kind TEXT, origin TEXT, name TEXT, time REAL, script TEXT, session INTEGER,"
           " inverts INTEGER DEFAULT 0, branch INTEGER DEFAULT 1,"
           " merge_from INTEGER DEFAULT 0, ord INTEGER DEFAULT 0);"
           "CREATE TABLE environment(id INTEGER PRIMARY KEY, json TEXT UNIQUE);"
           "CREATE TABLE user(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, UNIQUE(kind, name));"
           "CREATE TABLE session(id INTEGER PRIMARY KEY, env INTEGER, user INTEGER, host TEXT,"
           " access TEXT, opened REAL, closed REAL, uuid TEXT);"
           "CREATE TABLE op(txn INTEGER, idx INTEGER, op TEXT, ckind TEXT,"
           " cid INTEGER, cname TEXT, ctype TEXT, prop TEXT, ptype TEXT, meta TEXT,"
           " vbefore TEXT, vafter TEXT, derived INTEGER, touched INTEGER, PRIMARY KEY(txn, idx));"
           "CREATE TABLE version(num INTEGER PRIMARY KEY, uuid TEXT, branch INTEGER,"
           " kind TEXT, name TEXT, seq INTEGER, env INTEGER, docxml_hash TEXT, schema INTEGER,"
           " created REAL, manifest BLOB);"
           "CREATE TABLE objname(cid INTEGER PRIMARY KEY, name TEXT UNIQUE);"
           "CREATE TABLE lastgeoid(cid INTEGER PRIMARY KEY, id INTEGER);"
           "CREATE TABLE strtable(id INTEGER PRIMARY KEY, flags INTEGER, sids TEXT, data BLOB,"
           " postfix BLOB);"
           "CREATE TABLE strref(owner BLOB PRIMARY KEY, ranges BLOB) WITHOUT ROWID;"
           "CREATE TABLE entity(hash BLOB PRIMARY KEY, kind TEXT, enc TEXT, base BLOB,"
           " tier TEXT, size INTEGER, data BLOB);"
           "CREATE TABLE ref(entity BLOB, target BLOB, role TEXT, name TEXT, seq INTEGER,"
           " PRIMARY KEY(entity, role, name, target)) WITHOUT ROWID;"
           "CREATE TABLE branch(id INTEGER PRIMARY KEY, name TEXT UNIQUE,"
           " from_version INTEGER, from_seq INTEGER, head_seq INTEGER, id_base INTEGER,"
           " last_id INTEGER DEFAULT 0, created REAL, closed REAL, target INTEGER DEFAULT 0);"
           "CREATE TABLE heldfile(session INTEGER, ord INTEGER, file BLOB,"
           " branch INTEGER DEFAULT 0, PRIMARY KEY(session, ord)) WITHOUT ROWID;"
           "CREATE TABLE keepvalue(hash BLOB PRIMARY KEY, cid INTEGER, prop TEXT, seq INTEGER)"
           " WITHOUT ROWID;"
           "CREATE TABLE keepobject(cid INTEGER PRIMARY KEY);"
           "CREATE INDEX op_container ON op(cid, prop);"
           "CREATE INDEX ref_target ON ref(target, role);"
           "CREATE INDEX txn_ord ON txn(session, ord);"
           "CREATE INDEX version_hash ON version(docxml_hash);"
           "INSERT INTO user VALUES(1,'local','host');"
           "INSERT INTO session VALUES(1,0,1,'box','edit',1.0,0,'u-1');"
           "INSERT INTO txn(seq,parent,id,kind,origin,name,time,script,session)"
           " VALUES(1,0,1,'user','gui','Edit',1.5,'',1);"
           "INSERT INTO branch VALUES(1,'main',0,0,1,0,0,1.0,0,0);"
           "INSERT INTO branch VALUES(2,'side',0,1,1,1000,0,2.0,0,1);"
           "INSERT INTO keepvalue VALUES(x'00112233445566778899aabbccddeeff00112233',5,'Shape',1);");
    {
        auto store = App::TransactionStore::openSQLite(path);
        const auto branches = store->branches();
        ASSERT_EQ(branches.size(), 2U);
        EXPECT_EQ(branches[1].name, "side");
        EXPECT_EQ(branches[1].target, 1);
        EXPECT_EQ(branches[1].joined, 0);
        const auto kept = store->keptValues();
        ASSERT_EQ(kept.size(), 1U);
        EXPECT_EQ(kept.front().prop, "Shape");
        EXPECT_EQ(kept.front().kind, "");
        const auto users = store->users();
        ASSERT_EQ(users.size(), 1U);
        EXPECT_EQ(users.front().name, "host");
        EXPECT_EQ(users.front().parent, 0);
        const auto sessions = store->sessions();
        ASSERT_EQ(sessions.size(), 1U);
        EXPECT_EQ(sessions.front().user, 1);
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 4);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aStoreOfLayoutOneGetsObjectUids)
{
    // docs/TransactionLogJournal.md sec 36 U4: layout 2 adds `objuid`; a store of
    // layout 1 is brought to it, and the UIDs are read from the table and
    // from what the `create` and `remove` ops say.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-one") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
    }
    rawSql(path, "DROP TABLE objuid; PRAGMA user_version=1;");
    {
        auto store = App::TransactionStore::openSQLite(path);
        EXPECT_TRUE(store->objectUids().empty());
        App::LogTransaction t;
        t.parent = 0;
        t.branch = 1;
        t.kind = "user";
        t.name = "Make";
        std::vector<App::LogOp> ops(3);
        ops[0].op = "create";
        ops[0].ckind = "obj";
        ops[0].cid = 7;
        ops[0].cname = "Box";
        ops[0].meta = "{\"uid\":\"u-7\"}";
        ops[1].op = "remove";
        ops[1].ckind = "obj";
        ops[1].cid = 8;
        ops[1].cname = "Cyl";
        ops[1].meta = "{\"uid\":\"u-8\"}";
        ops[2].op = "create";
        ops[2].ckind = "obj";
        ops[2].cid = 9;
        ops[2].cname = "Old";
        EXPECT_GT(store->append(t, ops), 0);
        store->addObjectUids({{5, "u-5"}});
        std::map<long, std::string> uids;
        for (const auto& u : store->objectUids())
            uids.emplace(u.first, u.second);
        EXPECT_EQ(uids, (std::map<long, std::string> {{5, "u-5"}, {7, "u-7"}, {8, "u-8"}}));
        store->removeObjectState({5});
        uids.clear();
        for (const auto& u : store->objectUids())
            uids.emplace(u.first, u.second);
        EXPECT_EQ(uids.count(5), 0U);
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 4);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aStoreKeepsWhatAnObjectCounts)
{
    // docs/TransactionLogJournal.md sec 39.5: the last number an object gave of
    // each kind of thing it numbers, table `objcount`. A row is raised,
    // never lowered; an object's rows go with its other state. The table
    // came with no new layout: a store written before it gets it when
    // opened, and has no counts.
    using Counts = std::map<std::pair<long, int>, long>;
    auto read = [](App::TransactionStore& store) {
        Counts counts;
        for (const auto& c : store.objectCounts())
            counts[std::make_pair(std::get<0>(c), std::get<1>(c))] = std::get<2>(c);
        return counts;
    };
    const std::string path = Base::FileInfo::getTempFileName("txnlog-counts") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        EXPECT_TRUE(store->objectCounts().empty());
        store->addObjectCounts({{5, 0, 3}, {5, 1, 2}, {6, 0, 1}});
        store->addObjectCounts({{5, 0, 2}, {5, 1, 4}});
        EXPECT_EQ(read(*store), (Counts {{{5, 0}, 3}, {{5, 1}, 4}, {{6, 0}, 1}}));
    }
    {
        auto store = App::TransactionStore::openSQLite(path);
        EXPECT_EQ(read(*store), (Counts {{{5, 0}, 3}, {{5, 1}, 4}, {{6, 0}, 1}}));
        store->removeObjectState({5});
        EXPECT_EQ(read(*store), (Counts {{{6, 0}, 1}}));
    }
    const int version = rawInt(path, "PRAGMA user_version");
    rawSql(path, "DROP TABLE objcount;");
    {
        auto store = App::TransactionStore::openSQLite(path);
        EXPECT_TRUE(store->objectCounts().empty());
        store->addObjectCounts({{7, 1, 9}});
        EXPECT_EQ(read(*store), (Counts {{{7, 1}, 9}}));
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), version);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aFileCountsForItsObjects)
{
    // Sec 39.5: the next of an object's count is above its floor and above
    // every number given before, each kind apart; an object nothing refers
    // to any more is forgotten with its counts.
    auto& history = doc()->getFileHistory();
    EXPECT_EQ(history.nextObjectCount(5, 0, 0), 1);
    EXPECT_EQ(history.nextObjectCount(5, 0, 0), 2);
    EXPECT_EQ(history.nextObjectCount(5, 1, 0), 1);
    EXPECT_EQ(history.nextObjectCount(5, 0, 7), 8);
    EXPECT_EQ(history.nextObjectCount(5, 0, 3), 9);
    EXPECT_EQ(history.nextObjectCount(6, 0, 0), 1);
    history.noteObjectCount(5, 1, 4);
    history.noteObjectCount(5, 1, 2);
    EXPECT_EQ(history.nextObjectCount(5, 1, 0), 5);
    std::size_t names = 0;
    history.forgetObjects({6}, names);
    EXPECT_EQ(history.objectCounts().size(), 1U);
    EXPECT_EQ(history.objectCounts().count(std::make_pair(6L, 0)), 1U);
    EXPECT_EQ(history.nextObjectCount(5, 0, 0), 1);
}

TEST_F(TransactionLogTest, aStoreOfLayoutTwoGetsItsOpsPacked)
{
    // docs/TransactionLogJournal.md sec 37.4 P2: layout 3 keeps an op's hashes as
    // 20 bytes and its type and property names as ids of `name`; the rows of
    // a layout-2 store are packed when it is opened and read back the same.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-two") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
    }
    const std::string h1(40, 'a'), h2 = "0123456789abcdef0123456789abcdef01234567";
    const std::string layoutTwo =
           "DROP TABLE op; DROP TABLE name;"
           "CREATE TABLE op(txn INTEGER, idx INTEGER, op TEXT, ckind TEXT,"
           " cid INTEGER, cname TEXT, ctype TEXT, prop TEXT, ptype TEXT, meta TEXT,"
           " vbefore TEXT, vafter TEXT, derived INTEGER, touched INTEGER, PRIMARY KEY(txn, idx));"
           "INSERT INTO txn(seq,parent,id,kind,origin,name,time,script,session)"
           " VALUES(1,0,1,'user','gui','Edit',1.5,'',1);"
           "INSERT INTO op VALUES(1,0,'set','obj',3,'Box','Part::Box','Length',"
           " 'App::PropertyLength','','" + h1 + "','" + h2 + "',0,NULL);"
           "INSERT INTO op VALUES(1,1,'set','obj',3,'Box','Part::Box','Shape',"
           " 'Part::PropertyPartShape','','','pending',1,2);"
           "PRAGMA user_version=2;";
    rawSql(path, layoutTwo.c_str());
    {
        auto store = App::TransactionStore::openSQLite(path);
        const auto ops = store->ops(1);
        ASSERT_EQ(ops.size(), 2U);
        EXPECT_EQ(ops[0].ctype, "Part::Box");
        EXPECT_EQ(ops[0].prop, "Length");
        EXPECT_EQ(ops[0].ptype, "App::PropertyLength");
        EXPECT_EQ(ops[0].vbefore, h1);
        EXPECT_EQ(ops[0].vafter, h2);
        EXPECT_EQ(ops[1].prop, "Shape");
        EXPECT_EQ(ops[1].vbefore, "");
        EXPECT_EQ(ops[1].vafter, "pending");   // not a hash: kept as it is
        EXPECT_TRUE(ops[1].derived);
        EXPECT_EQ(ops[1].touched, 2);
        App::LogOp last;
        ASSERT_TRUE(store->lastOpOn("obj", 3, "Length", 0, 0, last));
        EXPECT_EQ(last.vafter, h2);
        EXPECT_FALSE(store->lastOpOn("obj", 3, "Height", 0, 0, last));
        EXPECT_EQ(store->derivedPropsOf(3), std::vector<std::string> {"Shape"});
        const auto values = store->valuesOf(3, "Length");
        ASSERT_EQ(values.size(), 1U);
        EXPECT_EQ(values.front().second, h2);

        // Written on: the names it has are reused, a new one is made.
        App::LogTransaction t;
        t.parent = 1;
        t.branch = 1;
        t.kind = "user";
        t.name = "More";
        std::vector<App::LogOp> more(1);
        more[0].op = "set";
        more[0].ckind = "obj";
        more[0].cid = 3;
        more[0].ctype = "Part::Box";
        more[0].prop = "Height";
        more[0].ptype = "App::PropertyLength";
        more[0].vbefore = h2;
        const int64_t seq = store->append(t, more);
        store->resolveAfter(seq, 0, h1);
        const auto back = store->ops(seq);
        ASSERT_EQ(back.size(), 1U);
        EXPECT_EQ(back[0].prop, "Height");
        EXPECT_EQ(back[0].vbefore, h2);
        EXPECT_EQ(back[0].vafter, h1);
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 4);
    // 4: the group of a row (docs/MultiViewEdit.md sec 12.11)
    EXPECT_EQ(rawInt(path, "SELECT COUNT(*) FROM pragma_table_info('txn') WHERE name='grp'"), 1);
    EXPECT_EQ(rawInt(path, "SELECT COUNT(*) FROM op WHERE typeof(prop)<>'integer'"), 0);
    EXPECT_EQ(rawInt(path, "SELECT COUNT(*) FROM op WHERE typeof(vbefore)='blob'"), 2);
    EXPECT_EQ(rawInt(path, "SELECT length(vafter) FROM op WHERE txn=1 AND idx=0"), 20);
    EXPECT_EQ(rawInt(path, "SELECT COUNT(*) FROM name"), 6);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aRecordKeepsItsNamesAsIds)
{
    // docs/TransactionLogJournal.md sec 37.4 P3: a record's property names go as
    // ids of `name`, a script past 128 bytes compressed; both read back as
    // the JSON written, and a short script that is not a record stays text.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-record") + ".db";
    std::string big = "{\"seconds\":0.5,\"objects\":[";
    for (int i = 0; i < 40; ++i) {
        if (i)
            big += ',';
        big += "{\"id\":" + std::to_string(i + 1)
             + ",\"s\":0.25,\"b\":1,\"p\":[\"Length\",\"Placement\"],\"a\":0,"
               "\"q\":[\"Shape\"]}";
    }
    big += "]}";
    const std::vector<std::string> scripts = {
        "{\"seconds\":0.5,\"objects\":[{\"id\":3,\"s\":0.25,\"b\":1,\"p\":[\"Length\"]}]}",
        big,
        "{\"seconds\":0.5,\"objects\":[{\"id\":3,\"error\":\"no \\\"shape\\\"\"}]}",
        "{\"version\":3,\"path\":\"" + std::string(200, 'x') + "\"}",
        "{\"version\":4}",
    };
    std::vector<int64_t> seqs;
    {
        auto store = App::TransactionStore::openSQLite(path);
        int64_t parent = 0;
        for (const auto& script : scripts) {
            App::LogTransaction t;
            t.parent = parent;
            t.branch = 1;
            t.kind = "recompute";
            t.name = "recompute";
            t.script = script;
            std::vector<App::LogOp> none;
            parent = store->append(t, none);
            seqs.push_back(parent);
        }
        for (size_t i = 0; i < scripts.size(); ++i) {
            const auto rows = store->transactions(seqs[i], 1);
            ASSERT_EQ(rows.size(), 1U);
            EXPECT_EQ(rows.front().script, scripts[i]) << i;
        }
    }
    auto typeOf = [&](int64_t seq) {
        const std::string sql = "SELECT typeof(script)='blob' FROM txn WHERE seq="
                              + std::to_string(seq);
        return rawInt(path, sql.c_str());
    };
    EXPECT_EQ(typeOf(seqs[0]), 1);   // names as ids
    EXPECT_EQ(typeOf(seqs[1]), 1);   // and compressed
    EXPECT_EQ(typeOf(seqs[2]), 0);   // no names: short text
    EXPECT_EQ(typeOf(seqs[3]), 1);   // compressed as it is
    EXPECT_EQ(typeOf(seqs[4]), 0);
    const std::string sql = "SELECT length(script) FROM txn WHERE seq=" + std::to_string(seqs[1]);
    EXPECT_LT(rawInt(path, sql.c_str()), static_cast<int>(big.size() / 4));
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aReadOnlyOlderStoreIsReadAsItIs)
{
    // The embedded copy as the guard reads it (sec 16.4) is a blob file that
    // may not be written: an older one is migrated in memory, the file left.
    const std::string path = makeSettledStore("txnlog-settled-ro");
    Base::FileInfo(path).setPermissions(Base::FileInfo::ReadOnly);
    {
        auto store = App::TransactionStore::openSQLite(path);
        EXPECT_EQ(store->getMeta("save_id"), "abc");
        App::LogBranch main;
        ASSERT_TRUE(store->findBranch("main", main));
        EXPECT_EQ(main.joined, 0);
    }
    EXPECT_EQ(rawInt(path, "PRAGMA user_version"), 0);
    Base::FileInfo(path).setPermissions(Base::FileInfo::ReadWrite);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aStoreNotOfThisBuildIsRefused)
{
    // Newer than this build: refused, never misread. From before the layout
    // settled (meta `schema` under 7): no step here knows it.
    const std::string newer = Base::FileInfo::getTempFileName("txnlog-newer") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(newer);
    }
    rawSql(newer, "PRAGMA user_version=99");
    EXPECT_THROW(App::TransactionStore::openSQLite(newer), Base::RuntimeError);
    Base::FileInfo(newer).deleteFile();

    const std::string older = makeSettledStore("txnlog-older");
    rawSql(older, "UPDATE meta SET value='5' WHERE key='schema'");
    EXPECT_THROW(App::TransactionStore::openSQLite(older), Base::RuntimeError);
    Base::FileInfo(older).deleteFile();

    // A new store has the version from the start.
    const std::string fresh = Base::FileInfo::getTempFileName("txnlog-fresh") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(fresh);
    }
    EXPECT_EQ(rawInt(fresh, "PRAGMA user_version"), 4);
    Base::FileInfo(fresh).deleteFile();
}

TEST_F(TransactionLogTest, branchesAreChainsInTheStore)
{
    // docs/TransactionLogJournal.md sec 26 (4.a): a branch is a named tip into the
    // parent tree; appending on it moves its head, and its history is the
    // chain from there, whatever else the store holds.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-branches") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        App::LogBranch main;
        ASSERT_TRUE(store->findBranch("main", main));
        EXPECT_EQ(main.id, 1);
        EXPECT_EQ(main.head, 0);

        auto row = [&](int64_t parent, int64_t branch, const char* prop, const char* value) {
            App::LogTransaction t;
            t.parent = parent;
            t.branch = branch;
            t.kind = "user";
            t.name = prop;
            std::vector<App::LogOp> ops(1);
            ops[0].op = "set";
            ops[0].ckind = "obj";
            ops[0].cid = 7;
            ops[0].prop = prop;
            ops[0].vafter = value;
            return store->append(t, ops);
        };
        const int64_t a1 = row(0, 1, "A", "a1");
        const int64_t a2 = row(a1, 1, "B", "b1");
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = a2;
        side.head = a2;
        side.idBase = 100000;
        const int64_t sideId = store->addBranch(side);
        EXPECT_EQ(sideId, 2);
        const int64_t m3 = row(a2, 1, "A", "a2");        // main goes on
        const int64_t s3 = row(a2, sideId, "B", "b2");   // side forks off a2
        const int64_t s4 = row(s3, sideId, "A", "a3");
        const int64_t m4 = row(m3, 1, "B", "b3");

        ASSERT_TRUE(store->getBranch(1, main));
        EXPECT_EQ(main.head, m4);
        ASSERT_TRUE(store->getBranch(sideId, side));
        EXPECT_EQ(side.head, s4);
        EXPECT_EQ(side.idBase, 100000);
        App::LogBranch dup;
        dup.name = "side";
        EXPECT_THROW(store->addBranch(dup), Base::Exception);

        auto seqs = [](const std::vector<App::LogTransaction>& rows) {
            std::vector<int64_t> out;
            for (const auto& t : rows)
                out.push_back(t.seq);
            return out;
        };
        EXPECT_EQ(seqs(store->chain(m4)), (std::vector<int64_t> {a1, a2, m3, m4}));
        EXPECT_EQ(seqs(store->chain(s4)), (std::vector<int64_t> {a1, a2, s3, s4}));
        EXPECT_EQ(seqs(store->chain(s4, a2 + 1)), (std::vector<int64_t> {s3, s4}));
        for (const auto& t : store->chain(s4, s3))
            EXPECT_EQ(t.branch, sideId);

        // The newest op on a property, on one branch's chain or on any.
        App::LogOp op;
        ASSERT_TRUE(store->lastOpOn("obj", 7, "A", a1, m4, op));
        EXPECT_EQ(op.vafter, "a2");
        ASSERT_TRUE(store->lastOpOn("obj", 7, "A", a1, s4, op));
        EXPECT_EQ(op.vafter, "a3");
        ASSERT_TRUE(store->lastOpOn("obj", 7, "B", a2, m4, op));
        EXPECT_EQ(op.vafter, "b3");
        EXPECT_FALSE(store->lastOpOn("obj", 7, "B", s3, s4, op));
        ASSERT_TRUE(store->lastOpOn("obj", 7, "A", a1, 0, op));
        EXPECT_EQ(op.txn, s4);

        EXPECT_TRUE(store->renameBranch(sideId, "renamed"));
        EXPECT_TRUE(store->findBranch("renamed", side));
        EXPECT_FALSE(store->renameBranch(99, "x"));
    }
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, compositeAndManifestHoldWithoutEdges)
{
    // docs/TransactionLogJournal.md sec 27.53-27.54: the hashes of `entity` and
    // `ref` are 20-byte blobs; a composite has no edge per value and a
    // version no manifest rows -- the collector reads both lists from the
    // entities themselves.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-held") + ".db";
    const std::string skel(40, 'a'), part(40, 'b'), orphan(40, 'd');
    const std::string data = "skeleton " + skel + "\nc Obj\np 3 " + part + " Integer\n";
    const std::string comp = App::hashBytes(data);
    std::string list;
    {
        auto store = App::TransactionStore::openSQLite(path);
        auto put = [&](const std::string& hash, const char* kind, const std::string& bytes,
                       std::vector<App::LogRef> refs = {}) {
            App::LogEntity e;
            e.hash = hash;
            e.kind = kind;
            e.enc = "raw";
            e.tier = "durable";
            e.size = bytes.size();
            e.data = bytes;
            e.refs = std::move(refs);
            store->putEntity(e);
        };
        put(skel, "skeleton", "<a>");
        put(part, "prop", "1");
        put(orphan, "prop", "2");
        put(comp, "composite", data, {App::LogRef {skel, "skeleton", ""}});
        App::LogVersion v;
        v.kind = "named";
        store->addVersion(v, {{"Document.xml", comp}});
        list = v.manifest;
        ASSERT_FALSE(list.empty());

        auto manifest = store->manifest(v.num);
        ASSERT_EQ(manifest.size(), 1u);
        EXPECT_EQ(manifest[0].entry, "Document.xml");
        EXPECT_EQ(manifest[0].hash, comp);
        App::LogEntity e;
        ASSERT_TRUE(store->getEntity(list, e));
        EXPECT_EQ(e.kind, "manifest");
        ASSERT_TRUE(store->getEntity(comp, e));
        ASSERT_EQ(e.refs.size(), 1u);
        EXPECT_EQ(e.refs[0].target, skel);
        auto raw = store->entitiesStoredAs("raw");
        EXPECT_NE(std::find(raw.begin(), raw.end(), part), raw.end());

        // A collection: the composite's value is held through its data and
        // the composite through the manifest; the orphan goes.
        store->truncate(0);
        EXPECT_TRUE(store->hasEntity(list));
        EXPECT_TRUE(store->hasEntity(comp));
        EXPECT_TRUE(store->hasEntity(skel));
        EXPECT_TRUE(store->hasEntity(part));
        EXPECT_FALSE(store->hasEntity(orphan));
        store->dropTier("durable", {});
        EXPECT_TRUE(store->hasEntity(part));
        // As stored: 20 bytes each (the store's own connection is in WAL
        // mode, which a second reader sees through).
        {
            sqlite3* db = nullptr;
            ASSERT_EQ(sqlite3_open(path.c_str(), &db), SQLITE_OK);
            sqlite3_stmt* s = nullptr;
            ASSERT_EQ(sqlite3_prepare_v2(db,
                                         "SELECT typeof(hash), length(hash) FROM entity"
                                         " UNION ALL SELECT typeof(entity), length(entity) FROM ref"
                                         " UNION ALL SELECT typeof(target), length(target) FROM ref",
                                         -1, &s, nullptr),
                      SQLITE_OK);
            int rows = 0;
            while (sqlite3_step(s) == SQLITE_ROW) {
                ++rows;
                EXPECT_STREQ(reinterpret_cast<const char*>(sqlite3_column_text(s, 0)), "blob");
                EXPECT_EQ(sqlite3_column_int(s, 1), 20);
            }
            sqlite3_finalize(s);
            EXPECT_EQ(rows, 6);   // four entities, one edge
            sqlite3_close(db);
        }
        // The version gone, everything it held goes with it.
        store->evictVersion(v.num);
        EXPECT_FALSE(store->hasEntity(list));
        EXPECT_FALSE(store->hasEntity(comp));
        EXPECT_FALSE(store->hasEntity(part));
    }
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, dropTierWithEvictionIsTheTwoCalls)
{
    // docs/TransactionLogJournal.md sec 27.69: the embedded copy's retention --
    // evict the versions, drop the cache tier -- as one collection keeps
    // exactly what the two calls one after the other keep.
    const std::string pathA = Base::FileInfo::getTempFileName("txnlog-tier") + ".db";
    const std::string pathB = Base::FileInfo::getTempFileName("txnlog-tier") + ".db";
    auto h = [](char c) { return std::string(40, c); };
    // Version 1 (evicted) lists p1 and the cache value p2; version 2 (kept)
    // lists p3 and the cache value k2. The ops name p2, k1, k3's delta d3,
    // k4 and k5; d4, the delta on k4, only version 1's composite lists.
    const std::string p1 = h('1'), p2 = h('2'), p3 = h('3'), k1 = h('4'), k2 = h('5');
    const std::string k3 = h('6'), d3 = h('7'), k4 = h('8'), d4 = h('9'), k5 = h('a');
    const std::string a5 = h('b'), skel = h('c');
    const std::string data1 = "skeleton " + skel + "\nc Obj\np 0 " + p1 + " A\np 1 " + p2
        + " B\np 2 " + d4 + " C\n";
    const std::string data2 = "skeleton " + skel + "\nc Obj\np 0 " + p3 + " A\np 1 " + k2
        + " B\n";
    const std::string c1 = App::hashBytes(data1), c2 = App::hashBytes(data2);
    int64_t v1 = 0;
    {
        auto store = App::TransactionStore::openSQLite(pathA);
        auto put = [&](const std::string& hash, const char* kind, const char* tier,
                       const std::string& bytes, const std::string& base = {},
                       std::vector<App::LogRef> refs = {}) {
            App::LogEntity e;
            e.hash = hash;
            e.kind = kind;
            e.enc = base.empty() ? "raw" : "delta";
            e.base = base;
            e.tier = tier;
            e.size = bytes.size();
            e.data = bytes;
            e.refs = std::move(refs);
            store->putEntity(e);
        };
        put(skel, "skeleton", "durable", "<a>");
        put(p1, "prop", "durable", "1");
        put(p2, "prop", "cache", "2");
        put(p3, "prop", "durable", "3");
        put(k1, "prop", "cache", "4");
        put(k2, "prop", "cache", "5");
        put(k3, "prop", "cache", "6");
        put(d3, "prop", "durable", "7", k3);
        put(k4, "prop", "cache", "8");
        put(d4, "prop", "durable", "9", k4);
        put(a5, "attach", "durable", "b");
        put(k5, "prop", "cache", "a", {}, {App::LogRef {a5, "attach", "file"}});
        put(c1, "composite", "durable", data1, {}, {App::LogRef {skel, "skeleton", ""}});
        put(c2, "composite", "durable", data2, {}, {App::LogRef {skel, "skeleton", ""}});
        App::LogVersion v;
        v.kind = "unnamed";
        store->addVersion(v, {{"Document.xml", c1}});
        v1 = v.num;
        App::LogVersion w;
        w.kind = "named";
        store->addVersion(w, {{"Document.xml", c2}});
        App::LogTransaction t;
        t.kind = "user";
        std::vector<App::LogOp> ops;
        for (const auto& value : {p2, k1, d3, k4, k5}) {
            App::LogOp op;
            op.op = "set";
            op.ckind = "obj";
            op.cid = 7;
            op.prop = "P";
            op.vafter = value;
            ops.push_back(op);
        }
        store->append(t, ops);
        store->copyTo(pathB);
        store->evictVersions({v1});
        store->dropTier("cache", {});
    }
    {
        auto store = App::TransactionStore::openSQLite(pathB);
        store->dropTier("cache", {v1});
    }
    auto contents = [](const std::string& path) {
        std::set<std::string> out;
        sqlite3* db = nullptr;
        EXPECT_EQ(sqlite3_open(path.c_str(), &db), SQLITE_OK);
        sqlite3_stmt* s = nullptr;
        EXPECT_EQ(sqlite3_prepare_v2(db,
                                     "SELECT 'e ' || hex(hash) FROM entity"
                                     " UNION ALL SELECT 'r ' || hex(entity) || hex(target) || role"
                                     " FROM ref UNION ALL SELECT 'v ' || num FROM version",
                                     -1, &s, nullptr),
                  SQLITE_OK);
        while (sqlite3_step(s) == SQLITE_ROW)
            out.insert(reinterpret_cast<const char*>(sqlite3_column_text(s, 0)));
        sqlite3_finalize(s);
        sqlite3_close(db);
        return out;
    };
    auto entity = [](const std::string& hash) {
        std::string upper = hash;
        std::transform(upper.begin(), upper.end(), upper.begin(), ::toupper);
        return "e " + upper;
    };
    const auto a = contents(pathA);
    const auto b = contents(pathB);
    EXPECT_EQ(a, b);
    // Kept: version 2's composite and what it lists, the cache value it
    // lists, and the cache base of a kept delta.
    for (const auto& kept : {c2, skel, p3, k2, d3, k3})
        EXPECT_TRUE(b.count(entity(kept))) << kept;
    // Gone: version 1 and what only it held; the cache values the ops alone
    // name, and what only they reached; the cache base of a delta gone.
    for (const auto& gone : {c1, p1, p2, k1, k5, a5, d4, k4})
        EXPECT_FALSE(b.count(entity(gone))) << gone;
    Base::FileInfo(pathA).deleteFile();
    Base::FileInfo(pathB).deleteFile();
}

TEST_F(TransactionLogTest, theCacheTierIsHeldUnderItsBudget)
{
    // docs/TransactionLogJournal.md sec 37.13: over the budget, of each property
    // the oldest values go first, the cheapest to recompute first across
    // properties, down to three quarters; the newest of a property, what a
    // version lists stay, and a delta kept on a value that goes is written
    // full.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-budget") + ".db";
    auto h = [](char c) { return std::string(40, c); };
    // Object 7, slow to recompute: v1..v5; version 1 lists v2, and v4 is a
    // delta on w1. Object 8, quick: w1..w3.
    const std::string v1 = h('1'), v2 = h('2'), v3 = h('3'), v4 = h('4'), v5 = h('5');
    const std::string w1 = h('6'), w2 = h('7'), w3 = h('8'), skel = h('9');
    const std::string listing = "skeleton " + skel + "\nc Obj\np 0 " + v2 + " A\n";
    const std::string c1 = App::hashBytes(listing);
    auto store = App::TransactionStore::openSQLite(path);
    auto put = [&](const std::string& hash, const char* tier, const std::string& bytes,
                   const std::string& base = {}, const char* kind = "prop") {
        App::LogEntity e;
        e.hash = hash;
        e.kind = kind;
        e.enc = base.empty() ? "raw" : "delta";
        e.base = base;
        e.tier = tier;
        e.size = bytes.size();
        e.data = bytes;
        store->putEntity(e);
    };
    for (const auto& v : {v1, v2, v3, v5, w1, w2, w3})
        put(v, "cache", std::string(1000, v[0]));
    std::string patch;
    ASSERT_TRUE(App::TransactionLog::deltaEncode(std::string(1000, '4'), std::string(1000, '6'),
                                                 patch));
    {
        App::LogEntity e;
        e.hash = v4;
        e.enc = "delta";
        e.base = w1;
        e.tier = "cache";
        e.size = 1000;
        e.data = patch;
        store->putEntity(e);
    }
    put(skel, "durable", "<a>", {}, "skeleton");
    put(c1, "durable", listing, {}, "composite");
    App::LogVersion version;
    version.kind = "unnamed";
    store->addVersion(version, {{"Document.xml", c1}});
    auto row = [&](long cid, const std::string& before, const std::string& after) {
        App::LogTransaction t;
        t.kind = "recompute";
        std::vector<App::LogOp> ops(1);
        ops[0].op = "set";
        ops[0].ckind = "obj";
        ops[0].cid = cid;
        ops[0].prop = "Shape";
        ops[0].derived = true;
        ops[0].vbefore = before;
        ops[0].vafter = after;
        store->append(t, ops);
    };
    row(7, {}, v1);
    row(8, {}, w1);
    row(7, v1, v2);
    row(8, w1, w2);
    row(7, v2, v3);
    row(7, v3, v4);
    row(8, w2, w3);
    row(7, v4, v5);
    App::LogTransaction rec;
    rec.kind = "recompute";
    rec.script = R"({"seconds":10.02,"objects":[{"id":7,"s":10},{"id":8,"s":0.01}]})";
    std::vector<App::LogOp> none;
    store->append(rec, none);

    // Under the budget: nothing goes.
    auto r = store->evictTier("cache", 7000, 0);
    EXPECT_EQ(r.values, 7u);   // v2 is the version's
    EXPECT_EQ(r.bytes, 6000u + patch.size());
    EXPECT_EQ(r.evicted, 0u);
    // Over it: 4500 bytes to reach. w1 first by cost, then w2, and that
    // reaches it. v4 was a delta on w1: it is written full and stays.
    r = store->evictTier("cache", 6000, 0);
    EXPECT_EQ(r.evicted, 2u);
    EXPECT_LT(r.left, 4500u);
    for (const auto& kept : {v1, v2, v3, v4, v5, w3})
        EXPECT_TRUE(store->hasEntity(kept)) << kept;
    for (const auto& gone : {w1, w2})
        EXPECT_FALSE(store->hasEntity(gone)) << gone;
    App::LogEntity e;
    ASSERT_TRUE(store->getEntity(v4, e));
    EXPECT_NE(e.enc, "delta");
    EXPECT_TRUE(e.base.empty());
    // By count: 5 values over 3, to 3 (three quarters, rounded up): v1 and
    // v3, the oldest of object 7; w3 is the newest of its property.
    r = store->evictTier("cache", 0, 3);
    EXPECT_EQ(r.values, 5u);
    EXPECT_EQ(r.evicted, 2u);
    for (const auto& gone : {v1, v3})
        EXPECT_FALSE(store->hasEntity(gone)) << gone;
    for (const auto& kept : {v2, v4, v5, w3})
        EXPECT_TRUE(store->hasEntity(kept)) << kept;
    // The rows keep their refs.
    EXPECT_EQ(store->ops(1).at(0).vafter, v1);
    store.reset();
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, branchesSwitchInPlace)
{
    // docs/TransactionLogJournal.md sec 26 (4.b): a branch from the head leaves the
    // document and its steps as they are; a switch makes the document the
    // other branch's head in place, with that branch's own steps; object
    // ids never collide across branches.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->openTransaction("edit");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    const auto mainUndos = doc()->getAvailableUndoNames();
    ASSERT_EQ(mainUndos.size(), 2u);

    const int64_t side = doc()->createBranch("side");
    ASSERT_EQ(side, 2);
    EXPECT_EQ(log().branch(), side);
    EXPECT_EQ(obj->Integer.getValue(), 2);
    EXPECT_EQ(doc()->getAvailableUndoNames(), mainUndos);   // still hot, still valid
    App::LogBranch sideRow;
    ASSERT_TRUE(log().store().getBranch(side, sideRow));
    ASSERT_GT(sideRow.fromVersion, 0);
    App::LogVersion forkVersion;
    ASSERT_TRUE(log().store().getVersion(sideRow.fromVersion, forkVersion));
    EXPECT_EQ(forkVersion.kind, "named");
    EXPECT_EQ(sideRow.idBase, 0);   // no stride: one counter for the file (sec 27.40)
    EXPECT_THROW(doc()->createBranch("side"), Base::Exception);

    doc()->openTransaction("side edit");
    obj->Integer.setValue(3);
    auto sideOnly = make("SideOnly");
    sideOnly->String.setValue("side");
    doc()->commitTransaction();
    const long sideOnlyId = sideOnly->getID();
    EXPECT_GT(sideOnlyId, obj->getID());
    const auto sideUndos = doc()->getAvailableUndoNames();

    ASSERT_TRUE(doc()->switchBranch("main"));
    EXPECT_EQ(log().branch(), 1);
    EXPECT_EQ(obj->Integer.getValue(), 2);   // the same object, in place
    EXPECT_FALSE(doc()->getObject("SideOnly"));
    EXPECT_EQ(doc()->getAvailableUndoNames(), mainUndos);
    EXPECT_EQ(doc()->getAvailableRedos(), 0);

    doc()->openTransaction("main edit");
    obj->Integer.setValue(4);
    auto mainOnly = make("MainOnly");
    doc()->commitTransaction();
    EXPECT_GT(mainOnly->getID(), sideOnlyId);   // past the other branch's

    ASSERT_TRUE(doc()->switchBranch("side"));
    EXPECT_EQ(obj->Integer.getValue(), 3);
    EXPECT_FALSE(doc()->getObject("MainOnly"));
    auto back = dynamic_cast<App::FeatureTest*>(doc()->getObject("SideOnly"));
    ASSERT_TRUE(back);
    EXPECT_EQ(back->getID(), sideOnlyId);
    EXPECT_STREQ(back->String.getValue(), "side");
    EXPECT_EQ(doc()->getAvailableUndoNames(), sideUndos);

    // Undo and redo are the branch's own, cold, and logged on it.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 2);
    EXPECT_FALSE(doc()->getObject("SideOnly"));
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 3);
    ASSERT_TRUE(doc()->getObject("SideOnly"));
    doc()->openTransaction("side again");
    auto sideTwo = make("SideTwo");
    doc()->commitTransaction();
    EXPECT_GT(sideTwo->getID(), sideOnlyId);   // the side's counter went on

    ASSERT_TRUE(doc()->switchBranch("main"));
    EXPECT_EQ(obj->Integer.getValue(), 4);
    EXPECT_TRUE(doc()->getObject("MainOnly"));
    EXPECT_FALSE(doc()->getObject("SideTwo"));

    // Each branch's rows are its chain; the switches are records on them.
    auto& store = log().store();
    for (const auto& t : store.chain(log().head())) {
        if (t.kind == "switch")
            EXPECT_EQ(t.branch, 1);
        EXPECT_NE(t.name, "side edit");
    }
    App::LogBranch sideNow;
    ASSERT_TRUE(store.getBranch(side, sideNow));
    bool sawSideEdit = false;
    for (const auto& t : store.chain(sideNow.head))
        sawSideEdit = sawSideEdit || t.name == "side edit";
    EXPECT_TRUE(sawSideEdit);
    EXPECT_THROW(doc()->switchBranch("nowhere"), Base::Exception);
}

TEST_F(TransactionLogTest, branchFromAnOlderVersion)
{
    // A branch from a version behind the head checks that version out; the
    // one it came from stays as it was.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    ASSERT_GT(v1, 0);
    doc()->openTransaction("later");
    obj->Integer.setValue(7);
    make("Later");
    doc()->commitTransaction();

    const int64_t old = doc()->createBranch("old", v1);
    ASSERT_GT(old, 0);
    EXPECT_EQ(obj->Integer.getValue(), 1);
    EXPECT_FALSE(doc()->getObject("Later"));
    App::LogVersion v;
    ASSERT_TRUE(log().store().getVersion(v1, v));
    EXPECT_EQ(v.kind, "named");
    // Undo reaches the rows since the document opened that this branch has:
    // the create, not "later".
    const auto undos = doc()->getAvailableUndoNames();
    ASSERT_EQ(undos.size(), 1u);
    EXPECT_EQ(undos.front(), "create");

    doc()->openTransaction("old edit");
    obj->Integer.setValue(8);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    EXPECT_EQ(obj->Integer.getValue(), 7);
    EXPECT_TRUE(doc()->getObject("Later"));
    ASSERT_TRUE(doc()->switchBranch("old"));
    EXPECT_EQ(obj->Integer.getValue(), 8);
    EXPECT_FALSE(doc()->getObject("Later"));
}

TEST_F(TransactionLogTest, evictionKeepsEachBranchsNewest)
{
    // Sec 26.2 item 5: the newest version of every branch outlives the
    // limit, so a switch checks out a version of its own branch.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    doc()->commitTransaction();
    const long keep = App::DocumentParams::getTransactionLogKeepVersions();
    App::DocumentParams::setTransactionLogKeepVersions(1);
    doc()->createBranch("side");   // snapshots main's tip, named as the fork
    doc()->openTransaction("side");
    obj->Integer.setValue(5);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));   // snapshots side's tip
    for (int i = 0; i < 3; ++i) {
        doc()->openTransaction("edit");
        obj->Integer.setValue(10 + i);
        doc()->commitTransaction();
        ASSERT_GT(doc()->snapshotToLog(), 0);
    }
    App::DocumentParams::setTransactionLogKeepVersions(keep);
    std::map<int64_t, int> perBranch;
    for (const auto& v : log().store().versions())
        ++perBranch[v.branch];
    EXPECT_TRUE(perBranch.count(2));   // side's tip survived main's snapshots
    ASSERT_TRUE(doc()->switchBranch("side"));
    EXPECT_EQ(obj->Integer.getValue(), 5);
}

TEST_F(TransactionLogTest, recoveryContinuesOnTheBranch)
{
    // A crash on a branch recovers that branch's head, and the log goes on
    // on it.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->createBranch("side");
    doc()->openTransaction("side");
    obj->Integer.setValue(6);
    doc()->commitTransaction();
    log().flush();

    const std::string crashed = tmp() + "txnlog-crashed-branch";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = doc()->TransientDir.getStrValue() + "/" + sub;
        const std::string to = crashed + "/" + sub;
        Base::FileInfo(to).createDirectories();
        if (!Base::FileInfo(from).isDir())
            continue;
        for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
            if (file.isFile())
                file.copyTo((to + "/" + file.fileName()).c_str());
        }
    }
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    const std::string name = recovered->getName();
    auto robj = dynamic_cast<App::FeatureTest*>(recovered->getObject("Obj"));
    ASSERT_TRUE(robj);
    EXPECT_EQ(robj->Integer.getValue(), 6);
    EXPECT_EQ(recovered->getTransactionLog()->branch(), 2);
    ASSERT_TRUE(recovered->switchBranch("main"));
    EXPECT_EQ(robj->Integer.getValue(), 1);
    App::GetApplication().closeDocument(name.c_str());
}

TEST_F(TransactionLogTest, trimAndDeleteBranches)
{
    // docs/TransactionLogJournal.md sec 16.7, 26 (4.e): a trim never takes what
    // another branch's history holds; a delete takes what only the branch
    // holds; what stays still checks out.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    ASSERT_GT(v1, 0);
    for (int i = 2; i <= 3; ++i) {
        doc()->openTransaction("edit");
        obj->Integer.setValue(i);
        doc()->commitTransaction();
    }
    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    obj->Integer.setValue(10);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    doc()->openTransaction("main edit");
    obj->Integer.setValue(4);
    doc()->commitTransaction();
    auto& store = log().store();
    const size_t before = store.transactions().size();

    // main's rows up to v1 are side's history too: nothing goes, v1 is named.
    EXPECT_EQ(doc()->trimBranch("main", v1), 0u);
    App::LogVersion v;
    ASSERT_TRUE(store.getVersion(v1, v));
    EXPECT_EQ(v.kind, "named");
    EXPECT_THROW(doc()->deleteBranch("main"), Base::Exception);   // the one we are on
    EXPECT_THROW(doc()->deleteBranch("nowhere"), Base::Exception);

    // Deleting side takes its own rows and its tip version, not the fork.
    App::LogBranch side;
    ASSERT_TRUE(store.findBranch("side", side));
    const int64_t fork = side.fromVersion;
    EXPECT_GT(doc()->deleteBranch("side"), 0u);
    EXPECT_FALSE(store.findBranch("side", side));
    EXPECT_EQ(store.branches().size(), 1u);
    for (const auto& t : store.transactions())
        EXPECT_NE(t.name, "side edit");
    ASSERT_TRUE(store.getVersion(fork, v));
    for (const auto& ver : store.versions())
        EXPECT_EQ(ver.branch, 1);

    // Now main's first rows are its alone: trimmed to v1, and the document
    // still branches from v1 and switches back.
    EXPECT_GT(doc()->trimBranch("main", v1), 0u);
    for (const auto& t : store.transactions())
        EXPECT_NE(t.name, "create");
    EXPECT_LT(store.transactions().size(), before);
    const auto undos = doc()->getAvailableUndoNames();
    EXPECT_EQ(std::count(undos.begin(), undos.end(), std::string("create")), 0);
    EXPECT_EQ(obj->Integer.getValue(), 4);
    doc()->createBranch("again", v1);
    EXPECT_EQ(obj->Integer.getValue(), 1);
    ASSERT_TRUE(doc()->switchBranch("main"));
    EXPECT_EQ(obj->Integer.getValue(), 4);

    // Trimmed to its head without a bridge (sec 27.71): every row only main
    // holds goes, the document stays as it is, and there is nothing left to
    // undo.
    EXPECT_GT(doc()->trimBranch("main", 0, false), 0u);
    EXPECT_EQ(obj->Integer.getValue(), 4);
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
    // No rows from here to `again`: the version is read whole, into a
    // document joined to this file's history (sec 27.60), not a scratch
    // one with a store of its own.
    std::vector<std::string> read;
    auto connection = App::GetApplication().signalFinishRestoreDocument.connect(
        [&](const App::Document& d) {
            if (&d == doc())
                return;
            read.emplace_back(d.getName());
            EXPECT_TRUE(d.testStatus(App::Document::VersionDoc)) << d.getName();
            EXPECT_EQ(&d.getFileHistory(), &doc()->getFileHistory()) << d.getName();
            EXPECT_FALSE(d.getTransactionLog()) << d.getName();
        });
    ASSERT_TRUE(doc()->switchBranch("again"));
    connection.disconnect();
    EXPECT_EQ(read.size(), 1u);
    for (const auto& name : read)
        EXPECT_FALSE(App::GetApplication().getDocument(name.c_str())) << name;
    EXPECT_EQ(obj->Integer.getValue(), 1);
    ASSERT_TRUE(doc()->switchBranch("main"));
    EXPECT_EQ(obj->Integer.getValue(), 4);
    bool record = false;
    for (const auto& t : store.transactions())
        record = record || t.kind == "trim";
    EXPECT_TRUE(record);
}

TEST_F(TransactionLogTest, trimLeavesABridgeToABranchForkedBelow)
{
    // docs/TransactionLogJournal.md sec 27.71 (user): where another branch shares
    // the history, a trim squashes the rows from the newest shared one up to
    // the kept version into that version's row, so the two histories still
    // meet in rows and a switch walks them -- no version is read whole.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    make("Old")->String.setValue("old");
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    ASSERT_GT(v1, 0);
    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    obj->Integer.setValue(10);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    for (int i = 2; i <= 4; ++i) {
        doc()->openTransaction("main edit");
        obj->Integer.setValue(i);
        doc()->commitTransaction();
    }
    doc()->openTransaction("main objects");
    make("New")->String.setValue("new");
    doc()->removeObject("Old");
    doc()->commitTransaction();
    auto& store = log().store();
    App::LogVersion fork;
    ASSERT_TRUE(store.getVersion(v1, fork));

    EXPECT_GT(doc()->trimBranch("main"), 0u);
    EXPECT_EQ(doc()->getAvailableUndos(), 0);
    App::LogBranch main, side;
    ASSERT_TRUE(store.findBranch("main", main));
    ASSERT_TRUE(store.findBranch("side", side));
    // The bridge hangs off the newest row side's history holds: at or
    // after the fork, before side's own.
    std::set<int64_t> onSide;
    for (const auto& t : store.chain(side.head))
        onSide.insert(t.seq);
    const auto chain = store.chain(main.head);
    int squash = 0;
    for (const auto& t : chain) {
        EXPECT_NE(t.name, "main edit");
        if (t.kind == "squash") {
            ++squash;
            EXPECT_TRUE(onSide.count(t.parent)) << t.parent;
            EXPECT_GE(t.parent, fork.seq);
        }
    }
    EXPECT_EQ(squash, 1);
    ASSERT_FALSE(chain.empty());
    EXPECT_EQ(chain.front().parent, 0);   // whole down to the start

    std::vector<std::string> read;
    auto connection = App::GetApplication().signalFinishRestoreDocument.connect(
        [&](const App::Document& d) {
            if (&d != doc())
                read.emplace_back(d.getName());
        });
    ASSERT_TRUE(doc()->switchBranch("side"));
    EXPECT_EQ(obj->Integer.getValue(), 10);
    EXPECT_TRUE(doc()->getObject("Old"));
    EXPECT_FALSE(doc()->getObject("New"));
    ASSERT_TRUE(doc()->switchBranch("main"));
    connection.disconnect();
    EXPECT_TRUE(read.empty()) << read.front();
    EXPECT_EQ(obj->Integer.getValue(), 4);
    EXPECT_FALSE(doc()->getObject("Old"));
    auto made = dynamic_cast<App::FeatureTest*>(doc()->getObject("New"));
    ASSERT_TRUE(made);
    EXPECT_EQ(std::string(made->String.getValue()), "new");
}

TEST_F(TransactionLogTest, squashFoldsTheNetChange)
{
    // docs/TransactionLogJournal.md sec 16.7 (4.e): the rows between two versions
    // become one transaction of their net change, which undoes -- cold, from
    // the log -- and redoes like any.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    make("Old")->String.setValue("old");
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    ASSERT_GT(v1, 0);

    doc()->openTransaction("edit");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    doc()->openTransaction("temp");
    make("Temp");
    doc()->commitTransaction();
    doc()->openTransaction("untemp");
    doc()->removeObject("Temp");
    doc()->commitTransaction();
    doc()->openTransaction("note");
    obj->addDynamicProperty("App::PropertyString", "Note", "Squash");
    static_cast<App::PropertyString*>(obj->getPropertyByName("Note"))->setValue("n");
    doc()->commitTransaction();
    doc()->openTransaction("kept");
    make("Kept")->String.setValue("k");
    doc()->commitTransaction();
    doc()->openTransaction("drop old");
    doc()->removeObject("Old");
    doc()->commitTransaction();
    const int64_t mid = doc()->snapshotToLog();
    doc()->openTransaction("edit again");
    obj->Integer.setValue(3);
    doc()->commitTransaction();
    const int64_t v2 = doc()->snapshotToLog();
    ASSERT_GT(v2, mid);
    const long keptId = doc()->getObject("Kept")->getID();

    auto& store = log().store();
    EXPECT_THROW(doc()->squashVersions(v2, v1), Base::Exception);
    ASSERT_TRUE(store.nameVersion(mid, "mid"));
    EXPECT_THROW(doc()->squashVersions(v1, v2), Base::Exception);   // a named one between
    ASSERT_TRUE(store.nameVersion(mid, ""));

    EXPECT_GT(doc()->squashVersions(v1, v2), 5u);
    App::LogVersion first, last, gone;
    ASSERT_TRUE(store.getVersion(v1, first));
    ASSERT_TRUE(store.getVersion(v2, last));
    EXPECT_FALSE(store.getVersion(mid, gone));
    const auto rows = store.chain(last.seq, first.seq + 1);
    ASSERT_EQ(rows.size(), 1u);
    EXPECT_EQ(rows[0].kind, "squash");
    EXPECT_EQ(rows[0].parent, first.seq);
    std::map<std::string, int> counts;
    bool tempMentioned = false;
    for (const auto& o : store.ops(rows[0].seq)) {
        ++counts[o.op];
        tempMentioned = tempMentioned || o.cname == "Temp";
    }
    EXPECT_FALSE(tempMentioned);   // born and gone inside: nothing
    EXPECT_EQ(counts["create"], 1);
    EXPECT_EQ(counts["remove"], 1);
    EXPECT_EQ(counts["addprop"], 1);

    // The document is what it was; the squash is one step, undone cold.
    EXPECT_EQ(obj->Integer.getValue(), 3);
    const auto undos = doc()->getAvailableUndoNames();
    ASSERT_FALSE(undos.empty());
    EXPECT_EQ(undos.front().rfind("Squash", 0), 0u);
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(obj->Integer.getValue(), 1);
    EXPECT_FALSE(obj->getPropertyByName("Note"));
    EXPECT_FALSE(doc()->getObject("Kept"));
    auto old = dynamic_cast<App::FeatureTest*>(doc()->getObject("Old"));
    ASSERT_TRUE(old);
    EXPECT_STREQ(old->String.getValue(), "old");
    EXPECT_FALSE(doc()->getObject("Temp"));
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(obj->Integer.getValue(), 3);
    auto note = dynamic_cast<App::PropertyString*>(obj->getPropertyByName("Note"));
    ASSERT_TRUE(note);
    EXPECT_STREQ(note->getValue(), "n");
    auto kept = dynamic_cast<App::FeatureTest*>(doc()->getObject("Kept"));
    ASSERT_TRUE(kept);
    EXPECT_EQ(kept->getID(), keptId);
    EXPECT_STREQ(kept->String.getValue(), "k");
    EXPECT_FALSE(doc()->getObject("Old"));

    // A branch forked between two versions keeps them from being squashed.
    const int64_t v3 = doc()->snapshotToLog();
    doc()->openTransaction("more");
    obj->Integer.setValue(5);
    doc()->commitTransaction();
    doc()->createBranch("fork");
    doc()->openTransaction("fork edit");
    obj->Integer.setValue(6);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    doc()->openTransaction("main more");
    obj->Integer.setValue(7);
    doc()->commitTransaction();
    const int64_t v4 = doc()->snapshotToLog();
    EXPECT_THROW(doc()->squashVersions(v3, v4), Base::Exception);
}

TEST_F(TransactionLogTest, fileHistoryIsTheFilesAndLivesInItsDirectory)
{
    // Sec 27.7, 5.b: the blob store and the log live in the history, in
    // the document's transient directory, registered under the file once
    // the document has one, and gone -- directory and registration -- with
    // the last document of the file.
    const std::string path = tmp() + "txnlog-filehistory.TStd";
    Base::FileInfo(path).deleteFile();
    auto& history = doc()->getFileHistory();
    EXPECT_EQ(history.directory(), doc()->TransientDir.getStrValue());
    EXPECT_EQ(&history.blobs(), &doc()->getFileBlobManager());
    EXPECT_EQ(history.home(), doc());
    EXPECT_TRUE(history.path().empty());

    doc()->openTransaction("create");
    make("Obj")->Integer.setValue(1);
    doc()->commitTransaction();
    const std::string logPath = log().path();
    EXPECT_EQ(logPath.compare(0, history.directory().size(), history.directory()), 0);

    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    // A save renames nothing, but the file is known now.
    EXPECT_EQ(history.path(), App::FileHistory::canonicalPath(path));
    EXPECT_EQ(App::FileHistory::find(path).get(), &history);

    const std::string dir = history.directory();
    closeAndRenew();
    EXPECT_FALSE(App::FileHistory::find(path));
    EXPECT_FALSE(Base::FileInfo(dir).exists());

    // Reopened: a history of its own again, in the new transient directory
    // (the restore renamed it after the file's Uid), registered anew.
    App::Document* opened = App::GetApplication().openDocument(path.c_str(), false);
    ASSERT_TRUE(opened);
    auto& again = opened->getFileHistory();
    EXPECT_EQ(again.directory(), opened->TransientDir.getStrValue());
    EXPECT_TRUE(Base::FileInfo(again.directory()).isDir());
    EXPECT_EQ(App::FileHistory::find(path).get(), &again);
    auto olog = opened->getTransactionLog();
    ASSERT_TRUE(olog);
    EXPECT_EQ(olog->path().compare(0, again.directory().size(), again.directory()), 0);
    App::GetApplication().closeDocument(opened->getName());
    Base::FileInfo(path).deleteFile();
}

namespace {

int64_t cursorBranch(App::Document* doc)
{
    auto log = doc->getTransactionLog();
    return log ? log->branch() : -1;
}

} // namespace

TEST_F(TransactionLogTest, versionDocumentsShareTheFilesLog)
{
    // Sec 27.5 ruling 3, 27.7: versions of one file open as documents of
    // their own, on the file's one log and blob store; one version, one
    // document.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    doc()->openTransaction("two");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    const int64_t v2 = doc()->snapshotToLog();
    doc()->openTransaction("three");
    obj->Integer.setValue(3);
    doc()->commitTransaction();

    const std::string path = tmp() + "txnlog-versions.TStd";
    Base::FileInfo(path).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));

    App::Document* d1 = doc()->openVersion(v1, false);
    ASSERT_TRUE(d1);
    ASSERT_NE(d1, doc());
    EXPECT_TRUE(d1->testStatus(App::Document::VersionDoc));
    // Editable, named for the branch its first change will take (sec 27.23):
    // main moved on, so a branch of its own, `main@v<v1>`.
    EXPECT_EQ(d1->FileName.getStrValue(), doc()->FileName.getStrValue() + "@main@v"
                                              + std::to_string(v1) + "@v" + std::to_string(v1));
    EXPECT_EQ(&d1->getFileHistory(), &doc()->getFileHistory());
    EXPECT_EQ(&d1->getFileBlobManager(), &doc()->getFileBlobManager());
    // The file is still registered as itself, not as the version.
    EXPECT_EQ(App::FileHistory::find(path).get(), &doc()->getFileHistory());
    auto o1 = dynamic_cast<App::FeatureTest*>(d1->getObject("Obj"));
    ASSERT_TRUE(o1);
    EXPECT_EQ(o1->Integer.getValue(), 1);
    ASSERT_TRUE(d1->getTransactionLog());
    EXPECT_TRUE(d1->getTransactionLog()->detached());
    EXPECT_EQ(d1->getTransactionLog()->detachedAt(), v1);
    EXPECT_EQ(d1->getTransactionLog()->lastSeq(), log().lastSeq());

    // Opened once: asking again gives the same document.
    EXPECT_EQ(doc()->openVersion(v1, false), d1);
    EXPECT_EQ(d1->openVersion(v1, false), d1);
    App::Document* d2 = doc()->openVersion(v2, false);
    ASSERT_TRUE(d2);
    EXPECT_NE(d2, d1);
    EXPECT_EQ(dynamic_cast<App::FeatureTest*>(d2->getObject("Obj"))->Integer.getValue(), 2);
    EXPECT_EQ(log().documents().size(), 3u);

    // Read-only as a partial document is: no save.
    EXPECT_FALSE(d1->save());
    // The live document is untouched by any of it.
    EXPECT_EQ(obj->Integer.getValue(), 3);
    EXPECT_EQ(cursorBranch(doc()), 1);

    App::GetApplication().closeDocument(d2->getName());
    App::GetApplication().closeDocument(d1->getName());
    EXPECT_EQ(log().documents().size(), 1u);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aVersionBranchesAtItsFirstChange)
{
    // Sec 27.5 ruling 3: a version that is not a branch tip gets a branch
    // of its own when it first changes; ids never collide with the file's.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    doc()->openTransaction("two");
    obj->Integer.setValue(2);
    make("Later");
    doc()->commitTransaction();
    const size_t branchesBefore = log().store().branches().size();

    App::Document* d1 = doc()->openVersion(v1, false);
    ASSERT_TRUE(d1);
    auto vlog = d1->getTransactionLog();
    ASSERT_TRUE(vlog);
    // Opening is not changing: no branch, no row.
    EXPECT_TRUE(vlog->detached());
    EXPECT_EQ(log().lastSeq(), vlog->lastSeq());
    EXPECT_EQ(log().store().branches().size(), branchesBefore);

    auto o1 = dynamic_cast<App::FeatureTest*>(d1->getObject("Obj"));
    ASSERT_TRUE(o1);
    d1->openTransaction("version edit");
    o1->Integer.setValue(10);
    auto made = d1->addObject("App::FeatureTest", "Made");
    d1->commitTransaction();
    EXPECT_FALSE(vlog->detached());
    EXPECT_NE(vlog->branch(), log().branch());
    App::LogBranch branch;
    ASSERT_TRUE(log().store().getBranch(vlog->branch(), branch));
    EXPECT_EQ(branch.name, "main@v" + std::to_string(v1));
    EXPECT_EQ(branch.fromVersion, v1);
    EXPECT_EQ(log().holderOf(branch.id), d1);
    EXPECT_EQ(log().holderOf(1), doc());
    // The fork is kept: named.
    App::LogVersion fork;
    ASSERT_TRUE(log().store().getVersion(v1, fork));
    EXPECT_EQ(fork.kind, "named");
    // Ids start above everything the file handed out.
    long highest = 0;
    for (auto o : doc()->getObjects())
        highest = std::max(highest, o->getID());
    EXPECT_GT(made->getID(), highest);
    EXPECT_EQ(branch.idBase, 0);
    const long madeId = made->getID();

    // Each document is its own: the live one did not move.
    EXPECT_EQ(obj->Integer.getValue(), 2);
    EXPECT_FALSE(doc()->getObject("Made"));
    EXPECT_EQ(o1->Integer.getValue(), 10);
    EXPECT_FALSE(d1->getObject("Later"));
    // Undo in the version document undoes its own edit.
    ASSERT_TRUE(d1->undo());
    EXPECT_EQ(o1->Integer.getValue(), 1);
    EXPECT_EQ(obj->Integer.getValue(), 2);
    // One counter for the file: the live document goes on past the version
    // document's id (sec 27.40 item 1).
    doc()->openTransaction("after");
    auto after = make("AfterMade");
    doc()->commitTransaction();
    EXPECT_GT(after->getID(), madeId);   // `made` went with the undo

    App::GetApplication().closeDocument(d1->getName());
    EXPECT_FALSE(log().holderOf(branch.id));
}

TEST_F(TransactionLogTest, aNameSaysVersionOrBranch)
{
    // Sec 27.23, 27.24: after the file, `@v<num>`, `@<branch>@v<num>` or
    // `@<branch>@`; the file is the longest prefix that is one, so a branch
    // name may hold `@v`.
    const std::string path = tmp() + "txnlog-names.TStd";
    Base::FileInfo(path).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    App::FileHistory::NameParts parts;
    EXPECT_FALSE(App::FileHistory::parseName(path, parts));
    ASSERT_TRUE(App::FileHistory::parseName(path + "@v3", parts));
    EXPECT_EQ(parts.file, path);
    EXPECT_TRUE(parts.branch.empty());
    EXPECT_EQ(parts.version, 3);
    ASSERT_TRUE(App::FileHistory::parseName(path + "@main@v3@v8", parts));
    EXPECT_EQ(parts.file, path);
    EXPECT_EQ(parts.branch, "main@v3");
    EXPECT_EQ(parts.version, 8);
    ASSERT_TRUE(App::FileHistory::parseName(path + "@main@v3@", parts));
    EXPECT_EQ(parts.branch, "main@v3");
    EXPECT_EQ(parts.version, 0);
    ASSERT_TRUE(App::FileHistory::parseName(path + "@v2@v5", parts));
    EXPECT_EQ(parts.branch, "v2");
    EXPECT_EQ(parts.version, 5);
    EXPECT_FALSE(App::FileHistory::parseName(path + "@", parts));
    EXPECT_FALSE(App::FileHistory::parseName(path + "@main", parts));
    EXPECT_FALSE(App::FileHistory::parseName(path + "@v0", parts));
    EXPECT_FALSE(App::FileHistory::parseName(path + "@v99999999999999999999", parts));
    std::string file = path + "@main@";
    EXPECT_EQ(App::FileHistory::splitVersion(file), -1);
    EXPECT_EQ(file, path);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aPinnedVersionIsFrozen)
{
    // Sec 27.22: a version is open at most twice, as the frozen instance
    // pins show -- every change refused -- and as an editable one.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    doc()->openTransaction("two");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    const std::string path = tmp() + "txnlog-frozen.TStd";
    Base::FileInfo(path).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    auto history = App::FileHistory::find(path);
    ASSERT_TRUE(history);

    App::Document* frozen = App::Document::openFileVersion(history, v1, false, nullptr, true);
    ASSERT_TRUE(frozen);
    EXPECT_TRUE(frozen->testStatus(App::Document::FrozenVersion));
    // by the separators a path has here: the name saved under is as it was
    // given, the version's as the history has it
    EXPECT_EQ(Base::FileInfo(frozen->FileName.getStrValue()).filePath(),
              Base::FileInfo(doc()->FileName.getStrValue() + "@v" + std::to_string(v1)).filePath());
    EXPECT_EQ(App::Document::openFileVersion(history, v1, false, nullptr, true), frozen);
    App::Document* editable = doc()->openVersion(v1, false);
    ASSERT_TRUE(editable);
    EXPECT_NE(editable, frozen);
    EXPECT_FALSE(editable->testStatus(App::Document::FrozenVersion));
    EXPECT_EQ(doc()->openVersion(v1, false), editable);

    auto fo = dynamic_cast<App::FeatureTest*>(frozen->getObject("Obj"));
    ASSERT_TRUE(fo);
    const int64_t rows = log().lastSeq();
    EXPECT_THROW(fo->Integer.setValue(99), Base::Exception);
    EXPECT_EQ(fo->Integer.getValue(), 1);
    EXPECT_THROW(frozen->addObject("App::FeatureTest", "More"), Base::Exception);
    EXPECT_THROW(frozen->removeObject("Obj"), Base::Exception);
    EXPECT_THROW(frozen->restoreVersion(v1), Base::Exception);
    EXPECT_THROW(frozen->saveVersionAsFile(), Base::Exception);
    fo->touch();
    EXPECT_EQ(frozen->recompute(), 0);
    EXPECT_FALSE(frozen->undo());
    // View state is not data.
    fo->Visibility.setValue(!fo->Visibility.getValue());
    EXPECT_EQ(log().lastSeq(), rows);

    // The editable instance takes edits, on a branch; the frozen one is
    // still the version.
    auto eo = dynamic_cast<App::FeatureTest*>(editable->getObject("Obj"));
    ASSERT_TRUE(eo);
    editable->openTransaction("edit");
    eo->Integer.setValue(7);
    editable->commitTransaction();
    EXPECT_EQ(eo->Integer.getValue(), 7);
    EXPECT_EQ(fo->Integer.getValue(), 1);
    EXPECT_EQ(editable->FileName.getStrValue(), doc()->FileName.getStrValue() + "@main@v"
                                                    + std::to_string(v1) + "@v"
                                                    + std::to_string(v1));

    // The tip form finds the holder of the branch.
    App::Document* tip = App::GetApplication().openDocument(
        (doc()->FileName.getStrValue() + "@main@v" + std::to_string(v1) + "@").c_str(), false);
    EXPECT_EQ(tip, editable);
    App::Document* own =
        App::GetApplication().openDocument((doc()->FileName.getStrValue() + "@main@").c_str(), false);
    EXPECT_EQ(own, doc());

    App::GetApplication().closeDocument(editable->getName());
    App::GetApplication().closeDocument(frozen->getName());
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, aFreeTipIsContinuedAndAHeldBranchIsNotSwitchedTo)
{
    // Sec 27.7, git's worktree rule: the version at a branch's tip, when
    // no document holds the branch, continues it; a branch another
    // document holds cannot be switched to.
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    obj->Integer.setValue(5);
    doc()->commitTransaction();
    const int64_t tip = doc()->snapshotToLog();
    ASSERT_TRUE(doc()->switchBranch("main"));
    App::LogBranch side;
    ASSERT_TRUE(log().store().findBranch("side", side));
    const size_t branchesBefore = log().store().branches().size();

    App::Document* d = doc()->openVersion(tip, false);
    ASSERT_TRUE(d);
    auto o = dynamic_cast<App::FeatureTest*>(d->getObject("Obj"));
    ASSERT_TRUE(o);
    EXPECT_EQ(o->Integer.getValue(), 5);
    d->openTransaction("continue side");
    o->Integer.setValue(6);
    d->commitTransaction();
    EXPECT_EQ(d->getTransactionLog()->branch(), side.id);
    EXPECT_EQ(log().store().branches().size(), branchesBefore);
    EXPECT_EQ(log().holderOf(side.id), d);

    // Held: the live document cannot switch to it, and stays where it is.
    EXPECT_THROW(doc()->switchBranch("side"), Base::Exception);
    EXPECT_EQ(log().branch(), 1);
    EXPECT_EQ(obj->Integer.getValue(), 1);

    // Let go: now it can, and it arrives at the version document's edit.
    App::GetApplication().closeDocument(d->getName());
    ASSERT_TRUE(doc()->switchBranch("side"));
    EXPECT_EQ(obj->Integer.getValue(), 6);
}

TEST_F(TransactionLogTest, theFilesLogOutlivesItsFirstDocument)
{
    // Sec 27.7: the history, its directory and its log live while any
    // document of the file does, the one that made it included.
    doc()->openTransaction("create");
    make("Obj")->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    // The live document is v1 until it changes, and would be what opening
    // v1 returns (one version, one document).
    EXPECT_EQ(doc()->openVersion(v1, false), doc());
    doc()->openTransaction("moved on");
    make("Other");
    doc()->commitTransaction();
    const std::string dir = doc()->getFileHistory().directory();
    App::Document* d1 = doc()->openVersion(v1, false);
    ASSERT_TRUE(d1);
    ASSERT_NE(d1, doc());
    const std::string name = d1->getName();

    closeAndRenew();
    EXPECT_TRUE(Base::FileInfo(dir).isDir());
    EXPECT_EQ(d1->getFileHistory().directory(), dir);
    EXPECT_FALSE(d1->getFileHistory().home());
    auto o = dynamic_cast<App::FeatureTest*>(d1->getObject("Obj"));
    ASSERT_TRUE(o);
    d1->openTransaction("after the first went");
    o->Integer.setValue(7);
    d1->commitTransaction();
    auto vlog = d1->getTransactionLog();
    ASSERT_TRUE(vlog);
    EXPECT_FALSE(vlog->detached());
    // Not main's tip (main moved on): a branch of its own.
    EXPECT_NE(vlog->branch(), 1);
    const auto rows = vlog->store().chain(vlog->head());
    ASSERT_FALSE(rows.empty());
    EXPECT_EQ(rows.back().name, "after the first went");

    App::GetApplication().closeDocument(name.c_str());
    EXPECT_FALSE(Base::FileInfo(dir).exists());
}

TEST_F(TransactionLogTest, aClosedFilesHistoryIsReadFromTheArchive)
{
    // Sec 27.13: a file's versions open with no document of the file open;
    // the history comes out of the archive, the file as found becomes the
    // version its copy numbers next, and the file opened later joins it.
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t v1 = doc()->snapshotToLog();
    ASSERT_TRUE(log().store().nameVersion(v1, "one"));
    doc()->openTransaction("two");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    const std::string path = tmp() + "txnlog-archive.TStd";
    Base::FileInfo(path).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    auto version = Base::freecad_dynamic_cast<App::PropertyString>(doc()->getPropertyByName("Version"));
    ASSERT_TRUE(version);
    const int64_t fileVersion = std::stoll(version->getValue());
    closeAndRenew();
    ASSERT_FALSE(App::FileHistory::find(path));

    std::string reason;
    auto history = App::FileHistory::openFile(path, &reason);
    ASSERT_TRUE(history) << reason;
    EXPECT_EQ(history->path(), App::FileHistory::canonicalPath(path));
    EXPECT_EQ(App::FileHistory::find(path), history);
    EXPECT_EQ(history->fileVersion(), fileVersion);
    EXPECT_FALSE(history->home());
    EXPECT_TRUE(Base::FileInfo(history->directory() + "/history/log.db").exists());

    App::Document* d1 = App::Document::openFileVersion(history, v1, false);
    ASSERT_TRUE(d1);
    EXPECT_TRUE(d1->testStatus(App::Document::VersionDoc));
    EXPECT_EQ(d1->FileName.getStrValue(),
              history->path() + "@main@v" + std::to_string(v1) + "@v" + std::to_string(v1));
    auto o1 = dynamic_cast<App::FeatureTest*>(d1->getObject("Obj"));
    ASSERT_TRUE(o1);
    EXPECT_EQ(o1->Integer.getValue(), 1);
    EXPECT_EQ(&d1->getFileHistory(), history.get());
    App::Document* df = App::Document::openFileVersion(history, fileVersion, false);
    ASSERT_TRUE(df);
    auto of = dynamic_cast<App::FeatureTest*>(df->getObject("Obj"));
    ASSERT_TRUE(of);
    EXPECT_EQ(of->Integer.getValue(), 2);
    const std::string d1Name = d1->getName();
    const std::string dfName = df->getName();

    // The file itself, opened now, joins the history the versions are on.
    App::Document* opened = App::GetApplication().openDocument(path.c_str(), false);
    ASSERT_TRUE(opened);
    EXPECT_EQ(&opened->getFileHistory(), history.get());
    auto live = dynamic_cast<App::FeatureTest*>(opened->getObject("Obj"));
    ASSERT_TRUE(live);
    EXPECT_EQ(live->Integer.getValue(), 2);
    ASSERT_TRUE(opened->getTransactionLog());
    EXPECT_EQ(opened->getTransactionLog()->branch(), 1);
    opened->openTransaction("live edit");
    live->Integer.setValue(3);
    opened->commitTransaction();
    EXPECT_EQ(o1->Integer.getValue(), 1);
    EXPECT_EQ(of->Integer.getValue(), 2);

    const std::string openedName = opened->getName();
    App::GetApplication().closeDocument(openedName.c_str());
    App::GetApplication().closeDocument(dfName.c_str());
    App::GetApplication().closeDocument(d1Name.c_str());
    const std::string dir = history->directory();
    history.reset();
    EXPECT_FALSE(App::FileHistory::find(path));
    EXPECT_FALSE(Base::FileInfo(dir).exists());

    // A file with no history in it has none to open.
    const std::string plain = tmp() + "txnlog-archive-plain.TStd";
    Base::FileInfo(plain).deleteFile();
    App::DocumentParams::setTransactionLog(1);
    doc()->openTransaction("plain");
    make("Plain");
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->saveAs(plain.c_str()));
    closeAndRenew();
    EXPECT_FALSE(App::FileHistory::openFile(plain, &reason));
    EXPECT_EQ(reason, "the file carries no history");
    Base::FileInfo(plain).deleteFile();
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, stringTableAndReferenceSets)
{
    // docs/TransactionLogJournal.md sec 27.50 items 2 and 4: the store keeps the
    // file's strings once, and each version's and value's ids as ranges
    // that go with their entity.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-strings") + ".db";
    const std::string kept(40, 'a'), gone(40, 'b');
    {
        auto store = App::TransactionStore::openSQLite(path);
        App::LogString s1;
        s1.id = 1;
        s1.data = std::string("E\0dge", 5);
        App::LogString s2;
        s2.id = 2;
        s2.flags = 8;
        s2.sids = "1 3:4";
        s2.data = "x";
        s2.postfix = ";:H";
        store->addStrings({s2, s1});
        App::LogString again = s1;
        again.data = "changed";
        store->addStrings({again});   // an id held is left as it is
        EXPECT_EQ(store->stringIds(), (std::vector<long> {1, 2}));
        auto all = store->strings();
        ASSERT_EQ(all.size(), 2u);
        EXPECT_EQ(all[0].data, s1.data);
        EXPECT_EQ(all[1].sids, "1 3:4");
        EXPECT_EQ(all[1].postfix, ";:H");
        EXPECT_EQ(all[1].flags, 8);
        auto some = store->strings({2});
        ASSERT_EQ(some.size(), 1u);
        EXPECT_EQ(some[0].id, 2);
        store->removeStrings({1});
        EXPECT_EQ(store->stringIds(), (std::vector<long> {2}));

        auto put = [&](const std::string& hash) {
            App::LogEntity e;
            e.hash = hash;
            e.enc = "raw";
            e.data = "v";
            e.size = 1;
            store->putEntity(e);
        };
        put(kept);
        put(gone);
        store->addStringRefs(kept, {{1, 3}, {10, 12}});
        store->addStringRefs(gone, {{4, 5}, {20, 20}});
        EXPECT_EQ(store->stringRefs(),
                  (std::vector<std::pair<long, long>> {{1, 5}, {10, 12}, {20, 20}}));
        // `kept` is named by an op, `gone` by nothing: a collection takes
        // `gone` and its ranges.
        App::LogTransaction t;
        t.kind = "user";
        std::vector<App::LogOp> ops(1);
        ops[0].op = "set";
        ops[0].ckind = "obj";
        ops[0].cid = 1;
        ops[0].prop = "P";
        ops[0].vafter = kept;
        store->append(t, ops);
        store->truncate(0);
        EXPECT_TRUE(store->hasEntity(kept));
        EXPECT_FALSE(store->hasEntity(gone));
        EXPECT_EQ(store->stringRefs(), (std::vector<std::pair<long, long>> {{1, 3}, {10, 12}}));
        store->clearStrings();
        EXPECT_TRUE(store->stringIds().empty());
    }
    Base::FileInfo(path).deleteFile();
}

// docs/WorkerProcess.md sec 15: strings a worker gave from a lease come in
// below what this file's table gave since, and so below the highest id the
// store holds; the next commit writes them all the same.
TEST_F(TransactionLogTest, stringsTakenInUnderALeaseReachTheStore)
{
    auto hasher = doc()->getStringHasher();
    ASSERT_TRUE(hasher);
    doc()->openTransaction("first");
    auto obj = make("Obj");
    auto a = hasher->getID("A");
    doc()->commitTransaction();
    const long leased = hasher->reserveBlock(8);
    ASSERT_GT(leased, a.value());
    doc()->openTransaction("after the lease");
    auto b = hasher->getID("B");
    obj->Integer.setValue(1);
    doc()->commitTransaction();
    log().flush();
    auto ids = log().store().stringIds();
    ASSERT_NE(std::find(ids.begin(), ids.end(), b.value()), ids.end());

    App::StringHasher::Row row;
    row.id = leased;
    row.data = "W";
    std::string why;
    ASSERT_TRUE(hasher->takeRows({row}, &why)) << why;
    auto w = hasher->getID(leased);
    ASSERT_TRUE(w);
    doc()->openTransaction("a worker's result");
    obj->Integer.setValue(2);
    doc()->commitTransaction();
    log().flush();
    ids = log().store().stringIds();
    EXPECT_NE(std::find(ids.begin(), ids.end(), leased), ids.end());
}

// Sec 27.67: values restored in a batch run afterRestore() once all are in,
// and a property removed before then -- a copy-on-change link removes and
// adds again the properties it mirrors when its target is restored -- is
// dropped from the batch, not called on.
TEST_F(TransactionLogTest, restoreBatchForgetsARemovedProperty)
{
    auto a = make("A");
    auto kept = a->addDynamicProperty("App::PropertyExpressionEngine", "Kept");
    auto gone = a->addDynamicProperty("App::PropertyExpressionEngine", "Gone");
    ASSERT_TRUE(kept);
    ASSERT_TRUE(gone);
    a->setExpression(App::ObjectIdentifier::parse(a, "Integer"),
                     std::shared_ptr<App::Expression>(App::Expression::parse(a, "1 + 1")));
    const App::CapturedValue value = App::captureValue(*doc(), a->ExpressionEngine);
    ASSERT_TRUE(value.ok);
    {
        App::RestoreBatch batch;
        App::restoreValue(*kept, value);
        App::restoreValue(*gone, value);
        ASSERT_TRUE(a->removeDynamicProperty("Gone"));
        batch.finish();
    }
    // The engine that stayed got its expression once the batch was done.
    auto engine = static_cast<App::PropertyExpressionEngine*>(kept);
    EXPECT_EQ(engine->getExpressions().size(), 1u);
}

// Sec 28.2 item 1: a merge row has a second parent, and a row's history is
// what both edges reach; one branch's chain still follows `parent` alone.
TEST_F(TransactionLogTest, aRowsHistoryFollowsBothParents)
{
    const std::string path = Base::FileInfo::getTempFileName("txnlog-history") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        auto row = [&](int64_t parent, int64_t branch, int64_t mergeFrom = 0) {
            App::LogTransaction t;
            t.parent = parent;
            t.branch = branch;
            t.kind = mergeFrom ? "merge" : "user";
            t.mergeFrom = mergeFrom;
            std::vector<App::LogOp> ops(1);
            ops[0].op = "set";
            ops[0].ckind = "obj";
            ops[0].cid = 7;
            ops[0].prop = "A";
            ops[0].vafter = "x";
            return store->append(t, ops);
        };
        auto seqs = [](const std::vector<App::LogTransaction>& rows) {
            std::vector<int64_t> out;
            for (const auto& t : rows)
                out.push_back(t.seq);
            return out;
        };
        const int64_t a1 = row(0, 1);
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = a1;
        side.head = a1;
        const int64_t sideId = store->addBranch(side);
        const int64_t s2 = row(a1, sideId);
        const int64_t m3 = row(a1, 1);
        const int64_t s4 = row(s2, sideId);
        const int64_t merge = row(m3, 1, s4);   // side into main
        const int64_t s6 = row(s4, sideId);
        const int64_t back = row(s6, sideId, merge);   // main back into side

        EXPECT_EQ(seqs(store->chain(merge)), (std::vector<int64_t> {a1, m3, merge}));
        EXPECT_EQ(seqs(store->history(merge)), (std::vector<int64_t> {a1, s2, m3, s4, merge}));
        EXPECT_EQ(seqs(store->history(s6)), (std::vector<int64_t> {a1, s2, s4, s6}));
        EXPECT_EQ(seqs(store->history(back)),
                  (std::vector<int64_t> {a1, s2, m3, s4, merge, s6, back}));
        EXPECT_TRUE(store->history(0).empty());
        for (const auto& t : store->transactions()) {
            EXPECT_EQ(t.mergeFrom, t.seq == merge ? s4 : (t.seq == back ? merge : 0)) << t.seq;
        }
        // A rewritten row keeps what it is given.
        App::LogTransaction t = store->chain(merge).back();
        std::vector<App::LogOp> none;
        store->replaceTransactions(t, none, {});
        EXPECT_EQ(store->chain(merge).back().mergeFrom, s4);
    }
    Base::FileInfo(path).deleteFile();
}

// Sec 28.2 item 3: what theirs changed and ours left alone goes in, as one
// transaction with theirs' head as its second parent; the next merge starts
// where this one ended, and a merge back takes only what the other side did
// besides.
TEST_F(TransactionLogTest, mergeTakesWhatOursLeftAlone)
{
    doc()->openTransaction("create");
    auto a = make("A");
    a->Integer.setValue(1);
    a->String.setValue("a");
    auto b = make("B");
    b->Integer.setValue(1);
    doc()->commitTransaction();
    const int64_t fork = log().head();

    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    a->Integer.setValue(2);
    auto c = make("C");
    c->String.setValue("side");
    c->addDynamicProperty("App::PropertyInteger", "Extra", "Group", "doc");
    static_cast<App::PropertyInteger*>(c->getPropertyByName("Extra"))->setValue(7);
    doc()->commitTransaction();
    const long cId = c->getID();

    ASSERT_TRUE(doc()->switchBranch("main"));
    // Side's head once left: the switch put a snapshot record on it.
    log().flush();
    App::LogBranch sideRow;
    ASSERT_TRUE(log().store().findBranch("side", sideRow));
    const int64_t sideHead = sideRow.head;
    doc()->openTransaction("main edit");
    a->String.setValue("main");
    b->Integer.setValue(5);
    doc()->commitTransaction();
    EXPECT_FALSE(doc()->getObject("C"));

    auto preview = doc()->previewMerge("side");
    EXPECT_EQ(preview.base, fork);
    EXPECT_EQ(preview.theirs, sideHead);
    EXPECT_FALSE(preview.fastForward);
    EXPECT_EQ(preview.conflicts, 0u);
    std::map<std::string, std::string> kinds;
    for (const auto& ch : preview.changes)
        kinds[ch.key] = ch.kind + " " + ch.op;
    EXPECT_EQ(kinds["A.Integer"], "take set");
    EXPECT_EQ(kinds["C"], "take create");
    EXPECT_EQ(kinds.count("C.String"), 0u);   // goes in with its object
    EXPECT_EQ(kinds.count("A.String"), 0u);   // theirs did not change it
    EXPECT_EQ(a->Integer.getValue(), 1);      // a preview moves nothing

    const size_t undos = doc()->getAvailableUndoNames().size();
    auto result = doc()->mergeBranch("side");
    ASSERT_GT(result.seq, 0);
    EXPECT_TRUE(result.unresolved.empty());
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_STREQ(a->String.getValue(), "main");
    EXPECT_EQ(b->Integer.getValue(), 5);
    auto merged = dynamic_cast<App::FeatureTest*>(doc()->getObject("C"));
    ASSERT_TRUE(merged);
    EXPECT_EQ(merged->getID(), cId);
    EXPECT_STREQ(merged->String.getValue(), "side");
    auto extra = dynamic_cast<App::PropertyInteger*>(merged->getPropertyByName("Extra"));
    ASSERT_TRUE(extra);
    EXPECT_EQ(extra->getValue(), 7);
    EXPECT_STREQ(extra->getGroup(), "Group");
    EXPECT_EQ(doc()->getAvailableUndoNames().size(), undos + 1);   // one step
    log().flush();
    App::LogTransaction row;
    for (const auto& t : log().store().chain(log().head())) {
        if (t.seq == result.seq)
            row = t;
    }
    EXPECT_EQ(row.kind, "merge");
    EXPECT_EQ(row.mergeFrom, sideHead);
    EXPECT_EQ(row.branch, 1);
    EXPECT_NE(row.script.find("\"merge\""), std::string::npos);

    // Undone and redone like any step.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_STREQ(a->String.getValue(), "main");
    EXPECT_FALSE(doc()->getObject("C"));
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(a->Integer.getValue(), 2);
    ASSERT_TRUE(doc()->getObject("C"));
    EXPECT_EQ(doc()->getObject("C")->getID(), cId);

    // Merged already: nothing to do, no row.
    auto again = doc()->mergeBranch("side");
    EXPECT_EQ(again.seq, 0);
    EXPECT_TRUE(again.preview.changes.empty());

    // The merge back: main's own edits, and nothing of what side gave it.
    ASSERT_TRUE(doc()->switchBranch("side"));
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    b = dynamic_cast<App::FeatureTest*>(doc()->getObject("B"));
    EXPECT_STREQ(a->String.getValue(), "a");
    doc()->openTransaction("side again");
    a->Float.setValue(2.5);
    doc()->commitTransaction();
    auto backPreview = doc()->previewMerge("main");
    EXPECT_EQ(backPreview.base, sideHead);   // what main's merge took
    EXPECT_EQ(backPreview.conflicts, 0u);
    kinds.clear();
    for (const auto& ch : backPreview.changes)
        kinds[ch.key] = ch.kind + " " + ch.op;
    EXPECT_EQ(kinds["A.String"], "take set");
    EXPECT_EQ(kinds["B.Integer"], "take set");
    EXPECT_EQ(kinds.count("C"), 0u);
    EXPECT_EQ(kinds.count("A.Integer"), 0u);
    auto back = doc()->mergeBranch("main");
    ASSERT_GT(back.seq, 0);
    EXPECT_STREQ(a->String.getValue(), "main");
    EXPECT_EQ(b->Integer.getValue(), 5);
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 2.5);

    // And main takes side's one more edit, from where it last merged.
    ASSERT_TRUE(doc()->switchBranch("main"));
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    auto third = doc()->previewMerge("side");
    EXPECT_EQ(third.conflicts, 0u);
    ASSERT_GT(doc()->mergeBranch("side").seq, 0);
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 2.5);
    EXPECT_STREQ(a->String.getValue(), "main");
}

// Sec 28.2 item 3, 28.6 Q3: a property both changed, differently, is a
// conflict, and a conflict with no side refuses the merge with nothing
// moved; so are an object one side removed and the other changed or uses.
TEST_F(TransactionLogTest, mergeConflictsRefuseUntilPicked)
{
    doc()->openTransaction("create");
    auto a = make("A");
    a->Integer.setValue(1);
    a->String.setValue("a");
    auto gone = make("Gone");       // side removes it, main changes it
    auto used = make("Used");       // side removes it, main links to it
    auto back = make("Back");       // main removes it, side changes it
    back->String.setValue("base");
    back->Integer.setValue(1);
    doc()->commitTransaction();
    const long backId = back->getID();

    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    a->Integer.setValue(2);
    a->String.setValue("both");
    doc()->removeObject("Gone");
    doc()->removeObject("Used");
    back->Integer.setValue(9);
    doc()->commitTransaction();

    ASSERT_TRUE(doc()->switchBranch("main"));
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    gone = dynamic_cast<App::FeatureTest*>(doc()->getObject("Gone"));
    used = dynamic_cast<App::FeatureTest*>(doc()->getObject("Used"));
    ASSERT_TRUE(a && gone && used);
    doc()->openTransaction("main edit");
    a->Integer.setValue(3);
    a->String.setValue("both");
    gone->Integer.setValue(8);
    auto user = make("User");
    user->Link.setValue(used);
    doc()->removeObject("Back");
    doc()->commitTransaction();
    const int64_t headBefore = log().head();

    auto preview = doc()->previewMerge("side");
    std::map<std::string, App::Document::MergeChange> byKey;
    for (const auto& ch : preview.changes)
        byKey[ch.key] = ch;
    EXPECT_EQ(byKey["A.Integer"].kind, "conflict");
    EXPECT_NE(byKey["A.Integer"].ours, byKey["A.Integer"].theirs);
    EXPECT_NE(byKey["A.Integer"].base, byKey["A.Integer"].ours);
    EXPECT_EQ(byKey["A.String"].kind, "same");
    EXPECT_EQ(byKey["Gone"].kind, "conflict");
    EXPECT_EQ(byKey["Gone"].op, "remove");
    EXPECT_EQ(byKey["Used"].kind, "conflict");
    EXPECT_NE(byKey["Used"].note.find("User"), std::string::npos);
    EXPECT_EQ(byKey["Back"].kind, "conflict");
    EXPECT_EQ(byKey["Back"].op, "revive");
    EXPECT_EQ(preview.conflicts, 4u);

    // No side: refused, nothing moved, no row.
    auto refused = doc()->mergeBranch("side");
    EXPECT_EQ(refused.seq, 0);
    EXPECT_EQ(refused.unresolved.size(), 4u);
    EXPECT_EQ(a->Integer.getValue(), 3);
    EXPECT_TRUE(doc()->getObject("Gone"));
    EXPECT_FALSE(doc()->getObject("Back"));
    EXPECT_EQ(log().head(), headBefore);
    EXPECT_THROW(doc()->mergeBranch("side", {{"A.Integer", "mine"}}), Base::Exception);
    EXPECT_THROW(doc()->mergeBranch("nowhere"), Base::Exception);
    EXPECT_THROW(doc()->mergeBranch("main"), Base::Exception);

    // Sides picked, the rest by the fallback.
    auto result = doc()->mergeBranch("side", {{"A.Integer", "theirs"}, {"Back", "theirs"}},
                                     "ours");
    ASSERT_GT(result.seq, 0);
    EXPECT_TRUE(result.unresolved.empty());
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_TRUE(doc()->getObject("Gone"));    // ours kept
    EXPECT_TRUE(doc()->getObject("Used"));
    EXPECT_EQ(user->Link.getValue(), used);
    auto revived = dynamic_cast<App::FeatureTest*>(doc()->getObject("Back"));
    ASSERT_TRUE(revived);                     // back under its id, as theirs has it
    EXPECT_EQ(revived->getID(), backId);
    EXPECT_EQ(revived->Integer.getValue(), 9);
    EXPECT_STREQ(revived->String.getValue(), "base");
    log().flush();
    std::string script;
    for (const auto& t : log().store().chain(log().head())) {
        if (t.seq == result.seq)
            script = t.script;
    }
    EXPECT_NE(script.find("\"sides\""), std::string::npos);
    EXPECT_NE(script.find("\"theirs\""), std::string::npos);

    // One step back to where ours was.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(a->Integer.getValue(), 3);
    EXPECT_FALSE(doc()->getObject("Back"));
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(a->Integer.getValue(), 2);

    // The conflicts kept as ours are not asked again.
    auto again = doc()->previewMerge("side");
    EXPECT_TRUE(again.changes.empty());
}

// Sec 28.6 Q3: every conflict kept as ours writes nothing of theirs, but a
// record with the second parent, so the base moves.
TEST_F(TransactionLogTest, mergeKeepingOursIsARecord)
{
    doc()->openTransaction("create");
    auto a = make("A");
    a->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    a->Integer.setValue(2);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->switchBranch("main"));
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    doc()->openTransaction("main edit");
    a->Integer.setValue(3);
    doc()->commitTransaction();
    const size_t undos = doc()->getAvailableUndoNames().size();

    auto result = doc()->mergeBranch("side", {}, "ours");
    ASSERT_GT(result.seq, 0);
    EXPECT_EQ(a->Integer.getValue(), 3);
    EXPECT_EQ(doc()->getAvailableUndoNames().size(), undos);   // nothing to undo
    log().flush();
    EXPECT_TRUE(log().store().ops(result.seq).empty());
    App::LogBranch side;
    ASSERT_TRUE(log().store().findBranch("side", side));
    EXPECT_EQ(log().store().chain(log().head()).back().mergeFrom, side.head);
    EXPECT_TRUE(doc()->previewMerge("side").changes.empty());
}

// Sec 28.6 Q1: ours unchanged since the base takes theirs whole -- derived
// values with it, no recompute -- and one that did change recomputes.
TEST_F(TransactionLogTest, mergeFastForwardsWhenOursIsUnchanged)
{
    doc()->openTransaction("create");
    auto a = make("A");
    a->Integer.setValue(1);
    doc()->commitTransaction();
    doc()->recompute();
    const long execBase = a->ExecCount.getValue();

    doc()->createBranch("side");
    doc()->openTransaction("side edit");
    a->Integer.setValue(2);
    auto c = make("C");
    doc()->commitTransaction();
    doc()->recompute();
    doc()->recompute();
    const long execSide = a->ExecCount.getValue();
    ASSERT_GT(execSide, execBase);
    const long cExec = c->ExecCount.getValue();

    ASSERT_TRUE(doc()->switchBranch("main"));
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    EXPECT_EQ(a->ExecCount.getValue(), execBase);
    log().flush();
    // Main has not moved since the fork but for the record of the switch
    // back: side's rows are taken as they are (sec 30.4 P1).
    App::LogBranch mainRow;
    ASSERT_TRUE(log().store().getBranch(1, mainRow));
    const int64_t mainHead = mainRow.head;
    auto preview = doc()->previewMerge("side");
    EXPECT_TRUE(preview.fastForward);
    EXPECT_FALSE(preview.forward.empty());
    EXPECT_NE(preview.ours, preview.base);
    EXPECT_EQ(preview.conflicts, 0u);
    for (const auto& ch : preview.changes)
        EXPECT_NE(ch.kind, "derived") << ch.key;

    auto result = doc()->mergeBranch("side");
    ASSERT_GT(result.seq, 0);
    EXPECT_EQ(result.forwarded, preview.forward.size());
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    ASSERT_TRUE(a);
    EXPECT_EQ(a->Integer.getValue(), 2);
    // Theirs' own count, not one more: nothing was recomputed here, where
    // the merge has no row for what a recompute would change -- but what
    // the rows changed is marked to be computed again (sec 31.7).
    EXPECT_EQ(a->ExecCount.getValue(), execSide);
    auto merged = dynamic_cast<App::FeatureTest*>(doc()->getObject("C"));
    ASSERT_TRUE(merged);
    EXPECT_EQ(merged->ExecCount.getValue(), cExec);
    EXPECT_TRUE(a->isTouched());
    EXPECT_TRUE(merged->isTouched());
    log().flush();
    // The chain: side's rows as they were made, then main's record of the
    // switch, written again after them -- and no row of the merge's own.
    bool sawSwitch = false;
    bool sawEdit = false;
    int64_t last = 0;
    for (const auto& t : log().store().chain(log().head())) {
        EXPECT_GT(t.seq, last);   // a row is numbered after the one it follows
        last = t.seq;
        EXPECT_NE(t.seq, mainHead);
        EXPECT_NE(t.kind, "merge");
        if (t.name == "side edit") {
            EXPECT_EQ(t.kind, "user");
            EXPECT_EQ(t.branch, 1);   // side was made from main: main's now
            sawEdit = true;
        }
        if (t.kind == "switch" && t.seq > result.seq) {
            EXPECT_TRUE(sawEdit);
            sawSwitch = true;
        }
    }
    EXPECT_TRUE(sawSwitch);
    EXPECT_TRUE(sawEdit);
    // The steps are the rows of the chain, undone one at a time.
    int steps = 0;
    while (doc()->getObject("C") && steps < 8) {
        ASSERT_TRUE(doc()->undo());
        ++steps;
    }
    EXPECT_GT(steps, 0);
    a = dynamic_cast<App::FeatureTest*>(doc()->getObject("A"));
    ASSERT_TRUE(a);
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_FALSE(doc()->getObject("C"));
}

namespace {

App::FeatureTest* featureOf(App::Document* doc, const char* name)
{
    return dynamic_cast<App::FeatureTest*>(doc->getObject(name));
}

void edit(App::Document* doc, const char* what, const std::function<void()>& change)
{
    doc->openTransaction(what);
    change();
    doc->commitTransaction();
}

App::Document::BranchState stateOf(App::Document* doc)
{
    doc->getTransactionLog()->flush();
    return doc->branchState();
}

} // namespace

// Sec 30.3 S.a: a branch opened in a second document of the file. Neither
// follows the other; one is merged into the other when that is asked for,
// and a merge into the one that has not moved takes the rows as they are.
TEST_F(TransactionLogTest, aBranchInASecondDocumentIsMergedWhenAsked)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    App::Document* other = doc()->openNewBranch();
    ASSERT_TRUE(other);
    ASSERT_NE(other, doc());
    const std::string otherName = other->getName();
    auto state = stateOf(other);
    EXPECT_EQ(state.branch, "main~1");
    EXPECT_EQ(state.target, "main");
    EXPECT_EQ(state.ahead, 0u);
    EXPECT_EQ(state.behind, 0u);
    EXPECT_TRUE(stateOf(doc()).target.empty());
    EXPECT_EQ(other->getTransactionLog()->head(), log().head());
    ASSERT_TRUE(featureOf(other, "A"));
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 1);

    // What it does stays on its branch.
    edit(other, "longer", [&]() { featureOf(other, "A")->Integer.setValue(2); });
    edit(other, "new", [&]() {
        other->addObject("App::FeatureTest", "B");
        featureOf(other, "B")->String.setValue("theirs");
    });
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 1);
    EXPECT_FALSE(featureOf(doc(), "B"));
    state = stateOf(other);
    EXPECT_EQ(state.ahead, 2u);
    EXPECT_EQ(state.behind, 0u);

    // Merged when asked: main has not moved, so the rows are taken as made.
    auto preview = doc()->previewMerge("main~1");
    EXPECT_EQ(preview.conflicts, 0u);
    ASSERT_FALSE(preview.forward.empty());
    auto result = doc()->mergeBranch("main~1");
    EXPECT_EQ(result.forwarded, preview.forward.size());
    ASSERT_GT(result.seq, 0);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 2);
    ASSERT_TRUE(featureOf(doc(), "B"));
    EXPECT_EQ(featureOf(doc(), "B")->getID(), featureOf(other, "B")->getID());
    EXPECT_STREQ(featureOf(doc(), "B")->String.getValue(), "theirs");
    log().flush();
    int taken = 0;
    for (const auto& t : log().store().chain(log().head())) {
        if (t.name != "longer" && t.name != "new")
            continue;
        ++taken;
        EXPECT_EQ(t.kind, "user") << t.name;
        EXPECT_EQ(t.branch, 1) << t.name;   // main's now
    }
    EXPECT_EQ(taken, 2);
    EXPECT_EQ(result.seq, other->getTransactionLog()->head());
    for (const auto& t : log().store().chain(log().head()))
        EXPECT_NE(t.kind, "merge");   // no row of the merge's own
    state = stateOf(other);
    EXPECT_EQ(state.ahead, 0u);
    EXPECT_EQ(state.behind, 0u);
    // The other document is where it was, with its own steps.
    EXPECT_EQ(other->getAvailableUndoNames(), (std::vector<std::string> {"new", "longer"}));

    // The receiving document's steps are the rows of its chain.
    EXPECT_EQ(doc()->getAvailableUndoNames(),
              (std::vector<std::string> {"new", "longer", "create"}));
    ASSERT_TRUE(doc()->undo());
    EXPECT_FALSE(featureOf(doc(), "B"));
    EXPECT_TRUE(featureOf(other, "B"));
    ASSERT_TRUE(doc()->redo());
    ASSERT_TRUE(featureOf(doc(), "B"));

    // The other way: main does something, and the branch takes it when it
    // asks -- main's rows staying main's.
    edit(doc(), "ours", [&]() { featureOf(doc(), "A")->String.setValue("main"); });
    EXPECT_STRNE(featureOf(other, "A")->String.getValue(), "main");
    state = stateOf(other);
    EXPECT_EQ(state.ahead, 0u);
    EXPECT_GT(state.behind, 0u);
    auto pulled = other->mergeBranch("main");
    EXPECT_GT(pulled.forwarded, 0u);
    EXPECT_STREQ(featureOf(other, "A")->String.getValue(), "main");
    ASSERT_TRUE(featureOf(other, "B"));
    other->getTransactionLog()->flush();
    for (const auto& t : log().store().chain(other->getTransactionLog()->head())) {
        if (t.name == "ours")
            EXPECT_EQ(t.branch, 1);
    }
    state = stateOf(other);
    EXPECT_EQ(state.ahead, 0u);
    EXPECT_EQ(state.behind, 0u);

    // A branch is not its document: closed, it stays.
    App::GetApplication().closeDocument(otherName.c_str());
    App::LogBranch kept;
    EXPECT_TRUE(log().store().findBranch("main~1", kept));
    edit(doc(), "after", [&]() { featureOf(doc(), "A")->Integer.setValue(3); });
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
}

// Sec 30.4 P1: when both moved the merge is a row of its own, as sec 28
// has it, and the branch keeps its rows.
TEST_F(TransactionLogTest, aMergeOfTwoThatMovedIsARow)
{
    edit(doc(), "create", [&]() {
        make("A")->Integer.setValue(1);
        make("B")->Integer.setValue(1);
    });
    App::Document* other = doc()->openNewBranch("side");
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();

    edit(other, "theirs", [&]() { featureOf(other, "B")->Integer.setValue(7); });
    edit(doc(), "ours", [&]() { featureOf(doc(), "A")->Integer.setValue(3); });
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 1);
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 1);
    auto state = stateOf(other);
    EXPECT_EQ(state.ahead, 1u);
    EXPECT_EQ(state.behind, 1u);

    auto preview = doc()->previewMerge("side");
    EXPECT_TRUE(preview.forward.empty());
    auto result = doc()->mergeBranch("side");
    EXPECT_EQ(result.forwarded, 0u);
    ASSERT_GT(result.seq, 0);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 7);
    log().flush();
    bool sawMerge = false;
    for (const auto& t : log().store().chain(log().head())) {
        if (t.seq != result.seq)
            continue;
        sawMerge = true;
        EXPECT_EQ(t.kind, "merge");
        EXPECT_FALSE(log().store().ops(t.seq).empty());
    }
    EXPECT_TRUE(sawMerge);
    App::LogBranch side;
    ASSERT_TRUE(log().store().findBranch("side", side));
    bool kept = false;
    for (const auto& t : log().store().chain(side.head)) {
        if (t.name == "theirs") {
            EXPECT_EQ(t.branch, side.id);
            kept = true;
        }
    }
    EXPECT_TRUE(kept);
    // One step, undone like any.
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 1);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
    ASSERT_TRUE(doc()->redo());

    // The branch takes main, merge row and all, when it asks.
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 1);
    auto back = other->mergeBranch("main");
    EXPECT_TRUE(back.unresolved.empty());
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 3);
    EXPECT_EQ(featureOf(other, "B")->Integer.getValue(), 7);

    App::GetApplication().closeDocument(otherName.c_str());
}

// Sec 30.3 S.a: a conflict is found at the merge that was asked for, and
// nothing moves until a side is picked.
TEST_F(TransactionLogTest, aConflictWaitsForTheMergeThatIsAsked)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    App::Document* other = doc()->openNewBranch("side");
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();

    edit(other, "theirs", [&]() { featureOf(other, "A")->Integer.setValue(7); });
    edit(doc(), "ours", [&]() { featureOf(doc(), "A")->Integer.setValue(3); });
    // Each keeps working where it is; nothing is told to the other.
    edit(other, "theirs more", [&]() { featureOf(other, "A")->String.setValue("side"); });
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 7);

    log().flush();
    const int64_t head = log().head();
    auto refused = doc()->mergeBranch("side");
    EXPECT_EQ(refused.unresolved.size(), 1u);
    EXPECT_EQ(refused.seq, 0);
    EXPECT_EQ(log().head(), head);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
    EXPECT_STREQ(featureOf(doc(), "A")->String.getValue(), "4711");

    auto merged = doc()->mergeBranch("side", {{"A.Integer", "theirs"}});
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_GT(merged.seq, 0);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 7);
    EXPECT_STREQ(featureOf(doc(), "A")->String.getValue(), "side");

    App::GetApplication().closeDocument(otherName.c_str());
}

// Sec 30.4 P1: records on the receiving branch since the base -- a
// snapshot, a save -- are not movement: the merge is still a fast-forward.
// Their versions, the state at the base, stay there; the records follow
// the rows taken.
TEST_F(TransactionLogTest, aFastForwardKeepsTheRecordsBetween)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    App::Document* other = doc()->openNewBranch("side");
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    edit(other, "theirs", [&]() { featureOf(other, "A")->Integer.setValue(7); });

    const int64_t version = doc()->snapshotToLog();
    ASSERT_GT(version, 0);
    log().flush();
    App::LogVersion taken;
    ASSERT_TRUE(log().store().getVersion(version, taken));

    auto preview = doc()->previewMerge("side");
    EXPECT_NE(preview.ours, preview.base);
    ASSERT_FALSE(preview.forward.empty());
    auto result = doc()->mergeBranch("side");
    EXPECT_GT(result.forwarded, 0u);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 7);
    log().flush();
    App::LogVersion kept;
    ASSERT_TRUE(log().store().getVersion(version, kept));
    EXPECT_EQ(kept.seq, preview.base);
    bool sawBase = false;
    bool sawRow = false;
    bool sawRecord = false;
    int64_t last = 0;
    for (const auto& t : log().store().chain(log().head())) {
        EXPECT_GT(t.seq, last);
        last = t.seq;
        EXPECT_NE(t.seq, preview.ours);   // the record's old row is gone
        if (t.seq == preview.base)
            sawBase = true;
        if (t.name == "theirs") {
            EXPECT_TRUE(sawBase);
            sawRow = true;
        }
        if (sawRow && t.name != "theirs" && log().store().ops(t.seq).empty())
            sawRecord = true;
    }
    EXPECT_TRUE(sawRow);
    EXPECT_TRUE(sawRecord);
    // The other document still stands on its rows.
    EXPECT_EQ(other->getAvailableUndoNames(), (std::vector<std::string> {"theirs"}));
    ASSERT_TRUE(other->undo());
    EXPECT_EQ(featureOf(other, "A")->Integer.getValue(), 1);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 7);

    App::GetApplication().closeDocument(otherName.c_str());
}

namespace
{

App::Actor actor(App::Actor::Kind kind, const char* name, uint64_t login,
                 const char* access = "edit")
{
    App::Actor a;
    a.kind = kind;
    a.name = name;
    a.access = access;
    a.login = login;
    return a;
}

/// The user of row `seq`: its session's (sec 30.6).
App::LogUser authorOf(App::TransactionLog& log, int64_t seq)
{
    auto& store = log.store();
    int64_t session = 0;
    for (const auto& t : store.transactions(seq, 1)) {
        if (t.seq == seq)
            session = t.session;
    }
    int64_t user = 0;
    for (const auto& s : store.sessions()) {
        if (s.id == session)
            user = s.user;
    }
    for (const auto& u : store.users()) {
        if (u.id == user)
            return u;
    }
    return {};
}

/// The newest row named `name`, 0 for none.
int64_t rowNamed(App::TransactionLog& log, const std::string& name)
{
    int64_t seq = 0;
    for (const auto& t : log.store().transactions()) {
        if (t.name == name)
            seq = t.seq;
    }
    return seq;
}

}  // namespace

// Sec 30.3 S.b, 30.6: the author of a row is its session's user -- the
// desktop's for what nobody else did, the actor's for a transaction opened
// while one acted -- and one person's logins are one user.
TEST_F(TransactionLogTest, theAuthorOfARowIsItsSessionsUser)
{
    edit(doc(), "mine", [&]() { make("A")->Integer.setValue(1); });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 7);
    const App::Actor again = actor(App::Actor::Verified, "alice@example.com", 8);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 9);
    {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { featureOf(doc(), "A")->Integer.setValue(2); });
    }
    {
        App::ActorScope scope(again);
        edit(doc(), "hers again", [&]() { featureOf(doc(), "A")->Integer.setValue(3); });
    }
    {
        App::ActorScope scope(bob);
        edit(doc(), "his", [&]() { featureOf(doc(), "A")->Integer.setValue(4); });
    }
    edit(doc(), "mine again", [&]() { featureOf(doc(), "A")->Integer.setValue(5); });

    auto mine = authorOf(log(), rowNamed(log(), "mine"));
    EXPECT_EQ(mine.kind, "local");
    EXPECT_EQ(mine.name, "host");
    EXPECT_EQ(authorOf(log(), rowNamed(log(), "mine again")).id, mine.id);
    auto hers = authorOf(log(), rowNamed(log(), "hers"));
    EXPECT_EQ(hers.kind, "verified");
    EXPECT_EQ(hers.name, "alice@example.com");
    auto his = authorOf(log(), rowNamed(log(), "his"));
    EXPECT_EQ(his.kind, "invited");
    EXPECT_EQ(his.name, "bob");

    // Two logins of one person: two sessions, one user.
    auto& store = log().store();
    std::map<std::string, int64_t> sessionOf;
    for (const auto& t : store.transactions())
        sessionOf[t.name] = t.session;
    EXPECT_NE(sessionOf["hers"], sessionOf["hers again"]);
    EXPECT_NE(sessionOf["hers"], log().session());
    EXPECT_EQ(authorOf(log(), rowNamed(log(), "hers again")).id, hers.id);
    EXPECT_EQ(sessionOf["mine"], log().session());
    EXPECT_EQ(sessionOf["mine again"], log().session());
    EXPECT_EQ(store.users().size(), 3u);
    for (const auto& s : store.sessions()) {
        if (s.id != log().session())
            EXPECT_EQ(s.access, "edit");
    }

    // A transaction is its opener's, whoever closes it, and whenever: an
    // implicit one a client's event opened is closed at the event loop,
    // where nobody acts.
    {
        App::ActorScope scope(alice);
        featureOf(doc(), "A")->Integer.setValue(6);
    }
    doc()->commitImplicitTransaction();
    const int64_t implicit = log().store().transactions().back().seq;
    EXPECT_EQ(log().store().transactions().back().kind, "implicit");
    EXPECT_EQ(authorOf(log(), implicit).id, hers.id);

    // The recompute recorded while a transaction is open is its author's.
    {
        App::ActorScope scope(bob);
        doc()->openTransaction("his recompute");
        featureOf(doc(), "A")->Integer.setValue(7);
        doc()->recompute();
    }
    doc()->commitTransaction();
    const auto last = log().store().transactions().back();
    EXPECT_EQ(last.kind, "recompute");
    EXPECT_EQ(authorOf(log(), last.seq).id, his.id);
    EXPECT_EQ(authorOf(log(), rowNamed(log(), "his recompute")).id, his.id);

    // An undo is a row of whoever undid: the same user here, since a user
    // undoes its own steps (sec 30.10), under the login it has now.
    int64_t made = 0;
    for (const auto& t : log().store().transactions()) {
        if (t.name == "his recompute")
            made = t.session;
    }
    {
        App::ActorScope scope(actor(App::Actor::Invited, "bob", 10));
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    }
    const auto undone = log().store().transactions().back();
    EXPECT_EQ(undone.kind, "undo");
    EXPECT_EQ(authorOf(log(), undone.seq).id, his.id);
    EXPECT_NE(undone.session, made);
}

// A panel's Cancel closes its step and undoes it, so that it can be redone
// (CancelledStepsKept, register 1191). A step is its opener's, and nobody
// undoes another's: cancelled by another user, or while one acts who did not
// open it, it is thrown away as before, and never left in (register 1217).
TEST_F(TransactionLogTest, aStepCancelledByAnotherIsTakenBack)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 7);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 9);
    const auto value = [&]() { return featureOf(doc(), "A")->Integer.getValue(); };

    // By who opened it: gone, and there to redo
    {
        App::ActorScope scope(alice);
        doc()->openTransaction("hers");
        featureOf(doc(), "A")->Integer.setValue(2);
        {
            App::CancelledStepsKept kept;
            doc()->abortTransaction();
        }
        EXPECT_EQ(value(), 1);
        EXPECT_FALSE(doc()->hasPendingTransaction());
        EXPECT_EQ(doc()->getAvailableRedos(), 1);
    }

    // By another, and by the desktop's user, whom no actor stands for
    for (const App::Actor* who : {&bob, static_cast<const App::Actor*>(nullptr)}) {
        SCOPED_TRACE(who ? "by bob" : "by the desktop's user");
        {
            App::ActorScope scope(alice);
            doc()->openTransaction("hers, cancelled by another");
            featureOf(doc(), "A")->Integer.setValue(3);
        }
        {
            std::optional<App::ActorScope> scope;
            if (who)
                scope.emplace(*who);
            App::CancelledStepsKept kept;
            doc()->abortTransaction();
        }
        EXPECT_EQ(value(), 1);
        EXPECT_FALSE(doc()->hasPendingTransaction());
        featureOf(doc(), "A")->Integer.setValue(1);
        doc()->commitImplicitTransaction();
    }

    // What was there before is all still there to undo
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(featureOf(doc(), "A"), nullptr);
}

// Sec 30.6 U2: a login is a row with no ops, written when a connection is
// admitted, view-only ones too; leaving closes the session and writes
// nothing. U3: a name nothing verified is the same user each time, marked
// as declared.
TEST_F(TransactionLogTest, aLoginIsARecord)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    const App::Actor carol = actor(App::Actor::Declared, "carol", 21, "view");
    const App::Actor later = actor(App::Actor::Declared, "carol", 22, "view");
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 23);

    const int64_t first = log().login(carol);
    ASSERT_GT(first, 0);
    const int64_t second = log().login(alice);
    ASSERT_GT(second, first);
    auto& store = log().store();
    for (int64_t seq : {first, second}) {
        const auto rows = store.transactions(seq, 1);
        ASSERT_EQ(rows.size(), 1u);
        EXPECT_EQ(rows[0].kind, "login");
        EXPECT_TRUE(store.ops(seq).empty());
    }
    const auto row = store.transactions(first, 1)[0];
    EXPECT_EQ(row.name, "Login carol");
    EXPECT_NE(row.script.find("\"kind\":\"declared\""), std::string::npos) << row.script;
    EXPECT_NE(row.script.find("\"access\":\"view\""), std::string::npos) << row.script;
    EXPECT_NE(row.script.find("\"verified\":false"), std::string::npos) << row.script;
    EXPECT_EQ(authorOf(log(), first).kind, "declared");
    EXPECT_NE(store.transactions(second, 1)[0].script.find("\"verified\":true"),
              std::string::npos);

    // The row is the login's own session, opened by it.
    int64_t session = row.session;
    EXPECT_NE(session, log().session());
    auto closedOf = [&](int64_t id) {
        for (const auto& s : log().store().sessions()) {
            if (s.id == id)
                return s.closed;
        }
        return -1.0;
    };
    EXPECT_EQ(closedOf(session), 0.0);
    const auto count = store.transactions().size();
    EXPECT_TRUE(log().logout(carol));
    EXPECT_GT(closedOf(session), 0.0);
    EXPECT_EQ(log().store().transactions().size(), count);   // no row for leaving
    EXPECT_FALSE(log().logout(carol));

    // The same declared name again: another session of the same user.
    const int64_t third = log().login(later);
    ASSERT_GT(third, second);
    EXPECT_NE(log().store().transactions(third, 1)[0].session, session);
    EXPECT_EQ(authorOf(log(), third).id, authorOf(log(), first).id);

    // The desktop user logs in by opening the log: no row.
    EXPECT_EQ(log().login(App::Actor()), 0);
    // An undo steps over the logins: they are not steps.
    EXPECT_EQ(doc()->getAvailableUndoNames(), (std::vector<std::string> {"create"}));
}

// Sec 30.6: records are not movement. A login on the receiving branch does
// not turn a merge that can fast-forward into a merge row, and the login is
// still on the chain after it.
TEST_F(TransactionLogTest, aLoginDoesNotStandInAFastForwardsWay)
{
    edit(doc(), "create", [&]() { make("A")->Integer.setValue(1); });
    App::Document* other = doc()->openNewBranch("side");
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 31);
    {
        App::ActorScope scope(alice);
        edit(other, "theirs", [&]() { featureOf(other, "A")->Integer.setValue(7); });
    }
    const int64_t login = log().login(actor(App::Actor::Declared, "carol", 32, "view"));
    ASSERT_GT(login, 0);

    auto preview = doc()->previewMerge("side");
    ASSERT_FALSE(preview.forward.empty());
    auto result = doc()->mergeBranch("side");
    EXPECT_GT(result.forwarded, 0u);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 7);
    log().flush();
    bool sawLogin = false;
    bool sawTheirs = false;
    for (const auto& t : log().store().chain(log().head())) {
        EXPECT_NE(t.kind, "merge");
        if (t.kind == "login") {
            sawLogin = true;
            // Appended again past the rows taken, under the session it was
            // made in.
            EXPECT_TRUE(sawTheirs);
            EXPECT_EQ(authorOf(log(), t.seq).name, "carol");
        }
        if (t.name == "theirs") {
            sawTheirs = true;
            // Taken as made: each row under its author (sec 30.4 P1).
            EXPECT_EQ(authorOf(log(), t.seq).name, "alice@example.com");
        }
    }
    EXPECT_TRUE(sawLogin);
    EXPECT_TRUE(sawTheirs);

    App::GetApplication().closeDocument(otherName.c_str());
}

namespace
{

std::vector<std::string> undosOf(App::Document* doc, const App::Actor* who)
{
    if (!who)
        return doc->getAvailableUndoNames();
    App::ActorScope scope(*who);
    return doc->getAvailableUndoNames();
}

std::vector<std::string> redosOf(App::Document* doc, const App::Actor* who)
{
    if (!who)
        return doc->getAvailableRedoNames();
    App::ActorScope scope(*who);
    return doc->getAvailableRedoNames();
}

using Names = std::vector<std::string>;

}  // namespace

// Register 927: a commit that changed nothing -- every write put back the
// value that was there, so the log has no row for it -- leaves the document in
// the state it was in: the step after it applies its own copies, what its
// recompute derived among them. It went through the log, which had that lost.
TEST_F(TransactionLogTest, aCommitThatChangesNothingIsTheSameState)
{
    edit(doc(), "create", [&]() { make("A"); });
    doc()->recompute();
    auto a = featureOf(doc(), "A");
    edit(doc(), "step", [&]() { a->Integer.setValue(2); });
    doc()->recompute();   // derived values in a step of their own on top
    const long execs = a->ExecCount.getValue();
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_NE(a->ExecCount.getValue(), execs);
    ASSERT_FALSE(doc()->stepNeedsLog(false));

    const std::size_t rows = log().store().transactions().size();
    const long other = a->TypeOutput.getValue();
    a->TypeOutput.setValue(other + 1);
    a->TypeOutput.setValue(other);
    doc()->commitImplicitTransaction();
    ASSERT_EQ(log().store().transactions().size(), rows) << "precondition: no row";

    EXPECT_FALSE(doc()->stepNeedsLog(false));
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_EQ(a->ExecCount.getValue(), execs) << "the derived value comes back with the step";
    EXPECT_FALSE(doc()->stepNeedsLog(true));
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 4711);
}

// The other side of it: a commit of something the log does not record, a
// transient value here, has no row either, and does move the state. Put back it
// does not, and a cache never saved is no change to the document at all (sec
// 27.17).
TEST_F(TransactionLogTest, aChangeTheLogDoesNotRecordIsAnotherState)
{
    edit(doc(), "create", [&]() { make("A"); });
    auto a = featureOf(doc(), "A");
    // A step undone, `write` made with no row, and whether its redo then
    // finds another state
    auto moves = [&](const char* what, const std::function<void()>& write) {
        edit(doc(), what, [&]() { a->Integer.setValue(a->Integer.getValue() + 1); });
        EXPECT_TRUE(doc()->undo()) << what << ": " << doc()->undoRefusal();
        EXPECT_FALSE(doc()->stepNeedsLog(false)) << what;
        const std::size_t rows = log().store().transactions().size();
        write();
        doc()->commitImplicitTransaction();
        EXPECT_EQ(log().store().transactions().size(), rows) << what << ": precondition, no row";
        return doc()->stepNeedsLog(false);
    };
    EXPECT_FALSE(moves("nothing", []() {}));
    EXPECT_TRUE(moves("a transient value", [&]() {
        a->TypeTransient.setValue(a->TypeTransient.getValue() + 1);
    }));
    EXPECT_FALSE(moves("a transient value put back", [&]() {
        const long now = a->TypeTransient.getValue();
        a->TypeTransient.setValue(now + 1);
        a->TypeTransient.setValue(now);
    }));
    EXPECT_FALSE(moves("a cache added beside a value put back", [&]() {
        const long now = a->TypeOutput.getValue();
        a->TypeOutput.setValue(now + 1);
        a->addDynamicProperty("App::PropertyInteger", "Cache", "", "", App::Prop_NoPersist);
        a->TypeOutput.setValue(now);
    }));
    // its name and type are saved
    EXPECT_TRUE(moves("a transient property added", [&]() {
        a->addDynamicProperty("App::PropertyInteger", "Passing", "", "", App::Prop_Transient);
    }));
}

// With two users: a commit of his that changed nothing moves nothing for her.
TEST_F(TransactionLogTest, anothersCommitThatChangesNothingMovesNoState)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
    });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 41);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 42);
    auto a = featureOf(doc(), "A");
    auto b = featureOf(doc(), "B");
    {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { a->Integer.setValue(2); });
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        ASSERT_FALSE(doc()->stepNeedsLog(false));
    }
    {
        App::ActorScope scope(bob);
        edit(doc(), "his", [&]() {
            b->Integer.setValue(3);
            b->Integer.setValue(4711);
        });
    }
    {
        App::ActorScope scope(alice);
        EXPECT_FALSE(doc()->stepNeedsLog(false));
        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
        EXPECT_EQ(a->Integer.getValue(), 2);
    }
    // and one that changed something does
    {
        App::ActorScope scope(bob);
        edit(doc(), "his too", [&]() { b->Integer.setValue(3); });
    }
    {
        App::ActorScope scope(alice);
        EXPECT_TRUE(doc()->stepNeedsLog(true));
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(a->Integer.getValue(), 4711);
        EXPECT_EQ(b->Integer.getValue(), 3);
    }
}

// Register 927: what a recompute after the undo, or a making on a thread that
// ended after it, wrote is derived and nobody's work. A redo takes it back and
// applies its own copies, the values its recompute derived with them, each
// with a row; the redo after it finds nothing changed since.
TEST_F(TransactionLogTest, aRedoTakesBackWhatWasDerivedSinceTheUndo)
{
    edit(doc(), "create", [&]() { make("A"); });
    doc()->recompute();
    auto a = featureOf(doc(), "A");
    const long output = a->TypeOutput.getValue();
    const auto derive = [&](long value) {   // as a view's making at its end
        App::TransactionDerived derived(a);
        a->TypeOutput.setValue(value);
        doc()->commitImplicitTransaction();
    };
    edit(doc(), "one", [&]() { a->Integer.setValue(1); });
    doc()->recompute();
    derive(output + 1);
    const long one = a->ExecCount.getValue();
    edit(doc(), "two", [&]() { a->Integer.setValue(2); });
    doc()->recompute();
    derive(output + 2);
    const long two = a->ExecCount.getValue();
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_EQ(a->TypeOutput.getValue(), output);

    // twice: a step on the other
    derive(output + 7);
    derive(output + 8);
    ASSERT_TRUE(doc()->stepNeedsLog(false)) << "precondition: another state";
    const int64_t before = log().store().transactions().back().seq;
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_EQ(a->ExecCount.getValue(), one);
    EXPECT_EQ(a->TypeOutput.getValue(), output + 1);
    EXPECT_FALSE(a->isTouched());
    std::vector<std::string> kinds;
    for (const auto& t : log().store().transactions(before)) {
        if (t.seq > before)
            kinds.push_back(t.kind);
    }
    // two taken back; the step and the two that ride on it, each with a row
    EXPECT_EQ(kinds, (std::vector<std::string> {"undo", "undo", "redo", "redo", "redo"}));

    derive(output + 9);
    a->String.setValue("elsewhere");   // by hand, and put back: no change
    a->String.setValue("4711");
    doc()->commitImplicitTransaction();
    derive(output + 10);
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_EQ(a->ExecCount.getValue(), two);
    EXPECT_EQ(a->TypeOutput.getValue(), output + 2);
    EXPECT_EQ(doc()->getAvailableRedos(), 0);
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 4711);
    EXPECT_EQ(a->TypeOutput.getValue(), output);
}

// Only that: a write of someone's among it, or another user's recompute, is
// not taken back by a redo.
TEST_F(TransactionLogTest, aRedoTakesBackNobodysWork)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
    });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 41);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 42);
    auto a = featureOf(doc(), "A");
    auto b = featureOf(doc(), "B");
    const auto step = [&]() {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { a->Integer.setValue(a->Integer.getValue() + 1); });
        EXPECT_TRUE(doc()->undo()) << doc()->undoRefusal();
    };
    const auto redo = [&]() {
        App::ActorScope scope(alice);
        EXPECT_TRUE(doc()->redo()) << doc()->undoRefusal();
    };
    step();
    {
        App::ActorScope scope(bob);
        App::TransactionDerived derived(b);
        b->TypeOutput.setValue(5);
        doc()->commitImplicitTransaction();
    }
    redo();
    EXPECT_EQ(b->TypeOutput.getValue(), 5) << "his recompute's";
    step();
    {
        App::ActorScope scope(alice);
        b->Integer.setValue(6);
        doc()->commitImplicitTransaction();
        App::TransactionDerived derived(b);
        b->TypeOutput.setValue(7);
        doc()->commitImplicitTransaction();
    }
    redo();
    EXPECT_EQ(b->Integer.getValue(), 6) << "a write by hand";
}

// A write since the undo by anyone, a script's of one value too, is never taken
// back: the redo goes over it where it can, and says what is in the way where
// it cannot. Also where the write is to a value a recompute derived just
// before it, in the same step.
TEST_F(TransactionLogTest, aRedoNeverTakesBackAWriteByHand)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
    });
    auto a = featureOf(doc(), "A");
    auto b = featureOf(doc(), "B");
    const auto derive = [&](App::FeatureTest* obj, long value) {
        App::TransactionDerived derived(obj);
        obj->TypeOutput.setValue(value);
    };
    const auto undone = [&](const char* name) {
        edit(doc(), name, [&]() { a->Integer.setValue(a->Integer.getValue() + 1); });
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    };
    // between two late steps, and in one with a late value
    undone("one");
    derive(b, 1);
    doc()->commitImplicitTransaction();
    b->Integer.setValue(2);
    doc()->commitImplicitTransaction();
    derive(b, 3);
    b->Float.setValue(4.0);
    doc()->commitImplicitTransaction();
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), 4712);
    EXPECT_EQ(b->Integer.getValue(), 2);
    EXPECT_EQ(b->Float.getValue(), 4.0);
    EXPECT_EQ(b->TypeOutput.getValue(), 3);

    // the value a recompute derived, set by hand after it
    undone("two");
    derive(b, 5);
    b->TypeOutput.setValue(6);
    doc()->commitImplicitTransaction();
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(b->TypeOutput.getValue(), 6) << "set by hand last";

    // the step's own value: refused, said in words, and nothing moved
    undone("three");
    const long before = a->Integer.getValue();
    a->Integer.setValue(before + 50);
    doc()->commitImplicitTransaction();
    derive(b, 7);
    doc()->commitImplicitTransaction();
    EXPECT_FALSE(doc()->redo());
    EXPECT_NE(doc()->undoRefusal().find("Integer"), std::string::npos) << doc()->undoRefusal();
    EXPECT_NE(doc()->undoRefusal().find("no step of its own"), std::string::npos)
        << doc()->undoRefusal();
    EXPECT_EQ(doc()->undoRefusal().find("<implicit"), std::string::npos) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), before + 50);
    EXPECT_EQ(b->TypeOutput.getValue(), 7);
}

// Undo and redo, over and over with late derived values between, end in the
// same two states, the log replaying to the document each time; and after a
// save and a reopen the steps rebuilt from the log do the same.
TEST_F(TransactionLogTest, redoAfterRedoEndsInTheSameState)
{
    edit(doc(), "create", [&]() { make("A"); });
    doc()->recompute();
    edit(doc(), "step", [&]() { featureOf(doc(), "A")->Integer.setValue(2); });
    doc()->recompute();
    const auto derive = [](App::Document* in, long value) {
        auto a = featureOf(in, "A");
        App::TransactionDerived derived(a);
        a->TypeOutput.setValue(value);
        in->commitImplicitTransaction();
    };
    derive(doc(), 10);
    const auto stateOf = [](App::Document* in) {
        auto a = featureOf(in, "A");
        return std::vector<long> {a->Integer.getValue(), a->ExecCount.getValue(),
                                  a->TypeOutput.getValue(), a->isTouched()};
    };
    const auto done = stateOf(doc());
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    const auto undone = stateOf(doc());
    ASSERT_NE(done, undone);
    // Every value the log says the document has is the one it has: each row
    // starts where the last one of the property ended
    const auto adds = [](App::TransactionLog& log) {
        log.resolvePending();
        log.flush();
        std::map<std::pair<long, std::string>, std::string> at;
        for (const auto& t : log.store().transactions()) {
            for (const auto& o : log.store().ops(t.seq)) {
                if (o.op != "set" || o.ckind != "obj" || o.vafter.empty())
                    continue;
                auto& value = at[{o.cid, o.prop}];
                if (!value.empty() && !o.vbefore.empty())
                    EXPECT_EQ(value, o.vbefore) << "row " << t.seq << " " << t.kind << " " << o.prop;
                value = o.vafter;
            }
        }
    };
    const auto around = [&](App::Document* in, long value) {
        derive(in, value);
        derive(in, value + 1);
        ASSERT_TRUE(in->redo()) << in->undoRefusal();
        EXPECT_EQ(stateOf(in), done) << value;
        ASSERT_TRUE(in->undo()) << in->undoRefusal();
        EXPECT_EQ(stateOf(in), undone) << value;
    };
    for (long i = 0; i < 3; ++i)
        around(doc(), 100 + 10 * i);
    adds(log());

    // A crash with late values on top: the steps rebuilt from the rows are the
    // ones the session had, the redo not ended by them nor led by those that
    // were taken back
    derive(doc(), 200);
    log().flush();
    const auto undoNames = doc()->getAvailableUndoNames();
    const auto redoNames = doc()->getAvailableRedoNames();
    ASSERT_EQ(redoNames, (std::vector<std::string> {"step"}));
    const std::string crashed = tmp() + "txnlog-redo-crashed";
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = doc()->TransientDir.getStrValue() + "/" + sub;
        Base::FileInfo(crashed + "/" + sub).createDirectories();
        if (!Base::FileInfo(from).isDir())
            continue;
        for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
            if (file.isFile())
                file.copyTo((crashed + "/" + sub + "/" + file.fileName()).c_str());
        }
    }
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    EXPECT_EQ(recovered->getAvailableUndoNames(), undoNames);
    EXPECT_EQ(recovered->getAvailableRedoNames(), redoNames);
    ASSERT_TRUE(recovered->redo()) << recovered->undoRefusal();
    EXPECT_EQ(featureOf(recovered, "A")->Integer.getValue(), 2);
    EXPECT_EQ(featureOf(recovered, "A")->TypeOutput.getValue(), 10);
    ASSERT_TRUE(recovered->undo()) << recovered->undoRefusal();
    EXPECT_EQ(featureOf(recovered, "A")->Integer.getValue(), 4711);
    around(recovered, 300);
    adds(*recovered->getTransactionLog());
    App::GetApplication().closeDocument(recovered->getName());

    // Saved and opened again: the rows go on where they ended
    const std::string path = tmp() + "redo.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    const auto saved = stateOf(doc());
    closeAndRenew();
    auto again = App::GetApplication().openDocument(path.c_str());
    ASSERT_TRUE(again);
    again->setUndoMode(1);
    EXPECT_EQ(stateOf(again), saved);
    edit(again, "after", [&]() { featureOf(again, "A")->Integer.setValue(3); });
    again->recompute();
    derive(again, 400);
    const auto after = stateOf(again);
    for (long i = 0; i < 2; ++i) {
        ASSERT_TRUE(again->undo()) << again->undoRefusal();
        EXPECT_EQ(featureOf(again, "A")->Integer.getValue(), 4711);
        derive(again, 500 + i);
        ASSERT_TRUE(again->redo()) << again->undoRefusal();
        EXPECT_EQ(stateOf(again), after) << i;
    }
    ASSERT_TRUE(again->getTransactionLog());
    adds(*again->getTransactionLog());
    App::GetApplication().closeDocument(again->getName());
}

// Register 980: what waited for a recompute before the undo -- one the user
// declined as the file was opened -- is not the undo's to make. It keeps its
// mark, and what the undo left is made without it.
TEST_F(TransactionLogTest, anUndoMakesNothingThatWaitedBefore)
{
    edit(doc(), "create", [&]() {
        for (const char* name : {"A", "Reads", "Waits", "Above"})
            make(name);
    });
    auto a = featureOf(doc(), "A");
    auto reads = featureOf(doc(), "Reads");
    auto waits = featureOf(doc(), "Waits");
    auto above = featureOf(doc(), "Above");
    edit(doc(), "link", [&]() {
        reads->Link.setValue(a);
        above->LinkList.setValues({a, waits});
    });
    doc()->recompute();
    edit(doc(), "one", [&]() { a->Integer.setValue(1); });   // not recomputed
    edit(doc(), "two", [&]() { a->Integer.setValue(2); });
    doc()->recompute();
    edit(doc(), "three", [&]() { a->Integer.setValue(3); });
    doc()->recompute();
    waits->touch();
    const long made = waits->ExecCount.getValue();

    // back in a state all was made in: nothing to make
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_FALSE(a->isTouched());
    const std::size_t rows = log().store().transactions().size();
    EXPECT_FALSE(doc()->recomputeAfterUndo(true));
    EXPECT_EQ(log().store().transactions().size(), rows);
    EXPECT_EQ(waits->ExecCount.getValue(), made);
    EXPECT_TRUE(waits->isTouched()) << "still marked, for the tree to show";

    // back in one that was not: that is made, and what reads it
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_TRUE(a->isTouched());
    const long before = reads->ExecCount.getValue();
    EXPECT_TRUE(doc()->recomputeAfterUndo(true));
    EXPECT_FALSE(a->isTouched());
    EXPECT_GT(reads->ExecCount.getValue(), before);
    EXPECT_EQ(waits->ExecCount.getValue(), made);
    EXPECT_TRUE(waits->isTouched());
    EXPECT_FALSE(doc()->recomputeAfterUndo(true));

    // the user's own recompute makes it all
    doc()->recompute();
    EXPECT_FALSE(waits->isTouched());
    EXPECT_FALSE(above->isTouched());
}

// Register 980, the second half: what waited is made by the full recompute
// after the user's next step, in that step's own recompute row. The undo
// takes that row back with the step: the objects are as before the step,
// their mark with them, and the undo's recompute leaves them waiting -- made
// again, their row stood in the way of the redo.
TEST_F(TransactionLogTest, anUndoLeavesWaitingWhatItsStepsRecomputeMade)
{
    edit(doc(), "create", [&]() {
        for (const char* name : {"A", "Reads", "Waits", "WaitsReads", "Above"})
            make(name);
    });
    auto a = featureOf(doc(), "A");
    auto reads = featureOf(doc(), "Reads");
    auto waits = featureOf(doc(), "Waits");
    auto waitsReads = featureOf(doc(), "WaitsReads");
    auto above = featureOf(doc(), "Above");   // reads one put off, not put off itself
    edit(doc(), "link", [&]() {
        reads->Link.setValue(a);
        waitsReads->Link.setValue(a);
        above->Link.setValue(waits);
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    // put off, as a recompute declined when the file was opened
    waits->touch();
    waitsReads->touch();
    const long waited = waits->ExecCount.getValue();
    const long was = a->Integer.getValue();
    ASSERT_FALSE(above->isTouched());
    const bool aboveShown = above->mustRecompute();

    edit(doc(), "one", [&]() { a->Integer.setValue(1); });
    doc()->recompute();   // the full one: makes what waited too
    doc()->commitImplicitTransaction();
    ASSERT_GT(waits->ExecCount.getValue(), waited);
    ASSERT_FALSE(waits->isTouched());
    edit(doc(), "two", [&]() { a->Integer.setValue(2); });
    doc()->recompute();
    doc()->commitImplicitTransaction();

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_FALSE(waits->isTouched()) << "made in the state gone back to";
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(a->Integer.getValue(), was);
    EXPECT_TRUE(waits->isTouched()) << "its mark is back";
    EXPECT_TRUE(waitsReads->isTouched()) << "its mark is back";
    // the counts are results, put back with the rest
    const long made = waits->ExecCount.getValue();
    const long madeReads = waitsReads->ExecCount.getValue();
    EXPECT_EQ(made, waited);
    const long aboveMade = above->ExecCount.getValue();
    const std::size_t rows = log().store().transactions().size();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(above->ExecCount.getValue(), aboveMade) << "not made of what still waits";
    EXPECT_EQ(above->mustRecompute(), aboveShown) << "shown as before the step";
    EXPECT_EQ(waits->ExecCount.getValue(), made) << "not made again";
    EXPECT_EQ(waitsReads->ExecCount.getValue(), madeReads) << "not made again";
    EXPECT_TRUE(waits->isTouched()) << "still marked, for the tree to show";
    EXPECT_TRUE(waitsReads->isTouched()) << "still marked, for the tree to show";
    EXPECT_FALSE(a->isTouched());
    EXPECT_FALSE(reads->isTouched());
    EXPECT_EQ(log().store().transactions().size(), rows) << "no row of the undo's own";

    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(a->Integer.getValue(), 1);
    EXPECT_FALSE(waits->isTouched()) << "made by the step's recompute, put back";
    EXPECT_FALSE(waitsReads->isTouched());
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(a->Integer.getValue(), 2);
    EXPECT_FALSE(doc()->isTouched());

    // a second time round: the same marks, and no row of the undo's own
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    const std::size_t rowsAgain = log().store().transactions().size();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(log().store().transactions().size(), rowsAgain);
    EXPECT_TRUE(waits->isTouched());
    EXPECT_TRUE(waitsReads->isTouched());
    EXPECT_EQ(waits->ExecCount.getValue(), made);
    EXPECT_EQ(waitsReads->ExecCount.getValue(), madeReads);
    EXPECT_EQ(above->ExecCount.getValue(), aboveMade);
    EXPECT_EQ(above->mustRecompute(), aboveShown);
    EXPECT_FALSE(a->isTouched());

    // saved so and opened again, they are still marked
    const std::string path = tmp() + "txnlog-waits-on.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    const std::string copy = tmp() + "txnlog-waits-on-copy.TStd";
    ASSERT_TRUE(Base::FileInfo(path).copyTo(copy.c_str()));
    App::Document* opened = App::GetApplication().openDocument(copy.c_str(), false);
    ASSERT_TRUE(opened);
    EXPECT_TRUE(featureOf(opened, "Waits")->isTouched());
    EXPECT_TRUE(featureOf(opened, "WaitsReads")->isTouched());
    EXPECT_FALSE(featureOf(opened, "A")->isTouched());
    App::GetApplication().closeDocument(opened->getName());

    // and the user's own recompute makes them, as any: nothing is put off
    // for good
    EXPECT_TRUE(waits->isTouched());
    doc()->recompute();
    EXPECT_GT(waits->ExecCount.getValue(), made);
    EXPECT_GT(waitsReads->ExecCount.getValue(), madeReads);
    EXPECT_GT(above->ExecCount.getValue(), aboveMade);
    EXPECT_FALSE(waits->isTouched());
    EXPECT_FALSE(waitsReads->isTouched());
    EXPECT_FALSE(above->mustRecompute());
}

// Register 1027: a recompute INSIDE a step of the user's -- a command's set,
// recompute, commit; the tree's "Recompute object" -- writes into that step.
// What it writes while the document recomputes is the recompute's, in whatever
// step it is recorded: the undo puts the objects back waiting and its own
// recompute leaves them so. Made again, with a write that is no result (here
// an expression's), their row stood in the way of the redo.
TEST_F(TransactionLogTest, aRecomputeInsideAUsersStepIsUndoneToWaiting)
{
    edit(doc(), "create", [&]() {
        for (const char* name : {"A", "Src", "Waits", "Above"})
            make(name);
    });
    auto a = featureOf(doc(), "A");
    auto src = featureOf(doc(), "Src");
    auto waits = featureOf(doc(), "Waits");
    auto above = featureOf(doc(), "Above");
    edit(doc(), "link", [&]() {
        waits->setExpression(
            App::ObjectIdentifier::parse(waits, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(waits, "Src.Integer + 1")));
        above->Link.setValue(waits);
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    // put off, as a recompute declined when the file was opened, with a
    // change in it that is not made yet
    edit(doc(), "not made", [&]() { src->Integer.setValue(10); });
    waits->touch();
    doc()->clearUndos();
    const long was = waits->Integer.getValue();
    const long wasA = a->Integer.getValue();
    ASSERT_TRUE(src->isTouched());

    // set, recompute, commit
    edit(doc(), "one", [&]() {
        a->Integer.setValue(1);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(waits->Integer.getValue(), 11);
    ASSERT_FALSE(waits->isTouched());
    ASSERT_EQ(doc()->getAvailableUndos(), 1) << "the recompute's writes are in the user's step";

    for (int round = 1; round <= 2; ++round) {
        SCOPED_TRACE(round);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(a->Integer.getValue(), wasA);
        EXPECT_EQ(waits->Integer.getValue(), was) << "the expression's write is taken back";
        EXPECT_TRUE(waits->isTouched()) << "its mark is back";
        EXPECT_TRUE(src->isTouched()) << "its mark is back";
        const long made = waits->ExecCount.getValue();
        const long aboveMade = above->ExecCount.getValue();
        const std::size_t rows = log().store().transactions().size();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(waits->ExecCount.getValue(), made) << "not made again";
        EXPECT_EQ(above->ExecCount.getValue(), aboveMade) << "not made of what waits";
        EXPECT_EQ(waits->Integer.getValue(), was);
        EXPECT_TRUE(waits->isTouched()) << "still marked, for the tree to show";
        EXPECT_TRUE(src->isTouched());
        EXPECT_EQ(log().store().transactions().size(), rows) << "no row of the undo's own";

        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
        const std::size_t redone = log().store().transactions().size();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(a->Integer.getValue(), 1);
        EXPECT_EQ(waits->Integer.getValue(), 11) << "the recompute's value is put back";
        EXPECT_FALSE(waits->isTouched()) << "made by the step's recompute, put back";
        EXPECT_EQ(log().store().transactions().size(), redone) << "nothing made a second time";
    }

    // nothing is put off for good
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    const long made = waits->ExecCount.getValue();
    doc()->recompute();
    EXPECT_GT(waits->ExecCount.getValue(), made);
    EXPECT_EQ(waits->Integer.getValue(), 11);
    EXPECT_FALSE(waits->isTouched());
}

// The same, told per write and not per step: of two objects that waited, both
// written by the step's recompute, the one the user wrote too in that step is
// the user's -- made in the state gone back to, as a section whose line was
// moved back -- and the other is left waiting. The redo goes for both.
TEST_F(TransactionLogTest, aUsersWriteBesideTheRecomputesIsStillTheUsers)
{
    edit(doc(), "create", [&]() {
        for (const char* name : {"A", "Both", "Only"})
            make(name);
    });
    auto a = featureOf(doc(), "A");
    auto both = featureOf(doc(), "Both");
    auto only = featureOf(doc(), "Only");
    edit(doc(), "link", [&]() {
        both->setExpression(
            App::ObjectIdentifier::parse(both, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(both, "A.Integer + 1")));
        only->setExpression(
            App::ObjectIdentifier::parse(only, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(only, "A.Integer + 2")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    both->touch();
    only->touch();
    doc()->clearUndos();
    const long wasBoth = both->Integer.getValue();
    const long wasOnly = only->Integer.getValue();
    const double wasFloat = both->Float.getValue();

    edit(doc(), "one", [&]() {
        a->Integer.setValue(1);
        both->Float.setValue(2.5);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(both->Integer.getValue(), 2);
    ASSERT_EQ(only->Integer.getValue(), 3);
    ASSERT_EQ(doc()->getAvailableUndos(), 1);

    for (int round = 1; round <= 2; ++round) {
        SCOPED_TRACE(round);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(both->Integer.getValue(), wasBoth);
        EXPECT_EQ(only->Integer.getValue(), wasOnly);
        EXPECT_EQ(both->Float.getValue(), wasFloat);
        EXPECT_TRUE(only->isTouched()) << "its mark is back";
        const long madeBoth = both->ExecCount.getValue();
        const long madeOnly = only->ExecCount.getValue();
        doc()->recomputeAfterUndo(true);
        EXPECT_GT(both->ExecCount.getValue(), madeBoth) << "the user's: made where it is back at";
        EXPECT_FALSE(both->isTouched());
        EXPECT_EQ(only->ExecCount.getValue(), madeOnly) << "the recompute's alone: left waiting";
        EXPECT_TRUE(only->isTouched());
        EXPECT_EQ(both->Integer.getValue(), wasBoth);
        EXPECT_EQ(only->Integer.getValue(), wasOnly);

        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(a->Integer.getValue(), 1);
        EXPECT_EQ(both->Float.getValue(), 2.5);
        EXPECT_EQ(both->Integer.getValue(), 2);
        EXPECT_EQ(only->Integer.getValue(), 3);
        EXPECT_FALSE(only->isTouched());
    }
}

// And a write an execute() makes on ANOTHER object: made while the document
// recomputes, it rides as the recompute's. The undo takes it back and leaves
// the writer waiting; the redo puts it back. What the user sets in the step is
// an object of its own here: one the user wrote is the user's (the test above).
TEST_F(TransactionLogTest, anExecutesWriteOnAnotherObjectRidesAsTheRecomputes)
{
    {
        Base::PyGILStateLocker lock;
        Base::Interpreter().runString("class TxnLogWritesAnother:\n"
                                      "    def execute(self, obj):\n"
                                      "        d = obj.Document\n"
                                      "        d.getObject('Target').Integer = "
                                      "d.getObject('A').Integer + 5\n");
    }
    doc()->openTransaction("create");
    auto a = make("A");
    auto b = make("B");
    auto target = make("Target");
    auto writer = doc()->addObject("App::FeaturePython", "Writer");
    ASSERT_TRUE(a && b && target && writer);
    {
        Base::PyGILStateLocker lock;
        auto proxy = dynamic_cast<App::PropertyPythonObject*>(writer->getPropertyByName("Proxy"));
        ASSERT_TRUE(proxy);
        proxy->setValue(Base::Interpreter().runStringObject("TxnLogWritesAnother()"));
    }
    doc()->commitTransaction();
    doc()->recompute();
    doc()->commitImplicitTransaction();
    edit(doc(), "not made", [&]() { a->Integer.setValue(10); });
    writer->touch();
    doc()->clearUndos();
    const long was = target->Integer.getValue();

    edit(doc(), "one", [&]() {
        b->Integer.setValue(1);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(target->Integer.getValue(), 15);
    ASSERT_FALSE(writer->isTouched());
    ASSERT_EQ(doc()->getAvailableUndos(), 1);

    for (int round = 1; round <= 2; ++round) {
        SCOPED_TRACE(round);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(target->Integer.getValue(), was) << "the execute's write is taken back";
        EXPECT_TRUE(writer->isTouched()) << "its mark is back";
        const std::size_t rows = log().store().transactions().size();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(target->Integer.getValue(), was) << "the writer is not made again";
        EXPECT_TRUE(writer->isTouched());
        EXPECT_EQ(log().store().transactions().size(), rows) << "no row of the undo's own";

        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(b->Integer.getValue(), 1);
        EXPECT_EQ(target->Integer.getValue(), 15) << "put back by the redo";
        EXPECT_FALSE(writer->isTouched());
    }
}

// What the undo's own recompute makes of an object the user wrote stands
// between the document and the redo: an implicit row, every write in it a
// recompute's. With one that is no result -- an expression's, of a change the
// object waited with -- the redo was refused, as it was over a row of results
// before register 927. The row is taken back first, the same way.
TEST_F(TransactionLogTest, aRedoGoesOverWhatTheUndosRecomputeWrote)
{
    edit(doc(), "create", [&]() { make("Own"); });
    auto own = featureOf(doc(), "Own");
    edit(doc(), "link", [&]() {
        own->setExpression(
            App::ObjectIdentifier::parse(own, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(own, "ConstraintInt + 1")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 6);
    // it waits with a change of its own, not made
    edit(doc(), "not made", [&]() { own->ConstraintInt.setValue(10); });
    doc()->clearUndos();
    ASSERT_TRUE(own->isTouched());
    ASSERT_EQ(own->Integer.getValue(), 6);

    edit(doc(), "one", [&]() {
        own->ConstraintInt.setValue(20);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 21);
    ASSERT_EQ(doc()->getAvailableUndos(), 1);

    for (int round = 1; round <= 2; ++round) {
        SCOPED_TRACE(round);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(own->ConstraintInt.getValue(), 10);
        EXPECT_EQ(own->Integer.getValue(), 6) << "as it waited";
        EXPECT_TRUE(own->isTouched()) << "its mark is back";
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(own->Integer.getValue(), 11) << "the user's own: made where it is back at";
        EXPECT_FALSE(own->isTouched());

        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
        doc()->recomputeAfterUndo(true);
        EXPECT_EQ(own->ConstraintInt.getValue(), 20);
        EXPECT_EQ(own->Integer.getValue(), 21);
        EXPECT_FALSE(own->isTouched());
    }
}

// The same for a recompute the user asks for after the undo, with nothing
// open: whoever asked for it, a row of a recompute's writes alone is nobody's
// work, and the redo goes over it. The values are those the step recorded; an
// undo again leads back, and what the recompute by hand had made is made anew.
TEST_F(TransactionLogTest, aRedoGoesOverARecomputeByHand)
{
    edit(doc(), "create", [&]() {
        make("Own");
        make("Bad");
    });
    auto own = featureOf(doc(), "Own");
    auto bad = featureOf(doc(), "Bad");
    edit(doc(), "link", [&]() {
        own->setExpression(
            App::ObjectIdentifier::parse(own, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(own, "ConstraintInt + 1")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    edit(doc(), "not made", [&]() { own->ConstraintInt.setValue(10); });
    doc()->clearUndos();
    edit(doc(), "one", [&]() {
        own->ConstraintInt.setValue(20);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 21);
    ASSERT_FALSE(bad->isError());

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    ASSERT_EQ(own->Integer.getValue(), 6);
    doc()->recompute();   // by hand, nothing open
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 11);
    ASSERT_FALSE(own->isTouched());

    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(own->ConstraintInt.getValue(), 20);
    EXPECT_EQ(own->Integer.getValue(), 21) << "as the step recorded it";
    EXPECT_FALSE(own->isTouched());

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(own->ConstraintInt.getValue(), 10);
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(own->Integer.getValue(), 11) << "where the user was: made anew";
    EXPECT_FALSE(own->isTouched());
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(own->Integer.getValue(), 21);
}

// Not over a row with a write by hand in it, a script's with nothing open
// too: that one is somebody's. The redo is refused as before, saying what
// stands in its way, and nothing of the recompute beside it is taken back.
TEST_F(TransactionLogTest, aRedoIsRefusedOverAWriteByHandBesideARecomputes)
{
    edit(doc(), "create", [&]() {
        make("Own");
        make("Bad");
    });
    auto own = featureOf(doc(), "Own");
    auto bad = featureOf(doc(), "Bad");
    edit(doc(), "link", [&]() {
        own->setExpression(
            App::ObjectIdentifier::parse(own, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(own, "ConstraintInt + 1")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    edit(doc(), "not made", [&]() { own->ConstraintInt.setValue(10); });
    doc()->clearUndos();
    edit(doc(), "one", [&]() {
        own->ConstraintInt.setValue(20);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 21);
    ASSERT_FALSE(bad->isError());

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    own->ConstraintInt.setValue(15);   // a script's, nothing open
    doc()->recompute();
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 16);

    EXPECT_FALSE(doc()->redo());
    EXPECT_NE(doc()->undoRefusal().find("was changed since"), std::string::npos)
        << doc()->undoRefusal();
    EXPECT_NE(doc()->undoRefusal().find("Own."), std::string::npos) << doc()->undoRefusal();
    EXPECT_EQ(own->ConstraintInt.getValue(), 15) << "nothing taken back";
    EXPECT_EQ(own->Integer.getValue(), 16);
    EXPECT_FALSE(own->isTouched());
    EXPECT_EQ(doc()->getAvailableRedos(), 1) << "the step is still there to redo";
}

// And a recompute by hand that ended in an error in between: the redo goes
// over its row all the same, and the object is as the redone state had it.
TEST_F(TransactionLogTest, aRedoGoesOverARecomputeThatEndedInAnError)
{
    edit(doc(), "create", [&]() {
        make("Own");
        make("Bad");
    });
    auto own = featureOf(doc(), "Own");
    auto bad = featureOf(doc(), "Bad");
    edit(doc(), "link", [&]() {
        own->setExpression(
            App::ObjectIdentifier::parse(own, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(own, "ConstraintInt + 1")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    // it waits, and would fail as it is: not made
    edit(doc(), "not made", [&]() {
        own->ConstraintInt.setValue(10);
        bad->ExceptionType.setValue(2);
    });
    doc()->clearUndos();
    ASSERT_FALSE(bad->isError());
    edit(doc(), "one", [&]() {
        own->ConstraintInt.setValue(20);
        bad->ExceptionType.setValue(0);
        doc()->recompute();
    });
    doc()->commitImplicitTransaction();
    ASSERT_EQ(own->Integer.getValue(), 21);
    ASSERT_FALSE(bad->isError());
    ASSERT_FALSE(bad->isTouched());

    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    doc()->recompute();   // by hand: Bad fails where the undo put it
    doc()->commitImplicitTransaction();
    ASSERT_TRUE(bad->isError());
    ASSERT_EQ(own->Integer.getValue(), 11);

    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(own->Integer.getValue(), 21);
    EXPECT_EQ(bad->ExceptionType.getValue(), 0);
    EXPECT_FALSE(bad->isError()) << "as the redone state had it";
    EXPECT_FALSE(bad->isTouched());
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();   // and back, and again
    doc()->recomputeAfterUndo(true);
    ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    doc()->recomputeAfterUndo(true);
    EXPECT_EQ(own->Integer.getValue(), 21);
    EXPECT_FALSE(bad->isError());
}

// Transaction::absorb() joins a later step into an earlier one: a run of
// implicit steps where there is no log, quick commits where there is one.
// Where both wrote a property the earlier entry stays, for its value before
// -- and what it said of the write stayed with it: a recompute's value
// written over by hand in the later step was still "a recompute's" in the
// joined one, where within one transaction the later write takes the note
// off. Nothing acts on that today: with no log an undo's inverse has no notes
// and a redo's late steps are not looked for, and quick commits join on the
// one property both wrote by hand. So the claim is on the transaction itself:
// what a joined entry says holds of the two writes together.
TEST_F(TransactionLogTest, aJoinedStepSaysOfAWriteWhatBothStepsSaid)
{
    edit(doc(), "create", [&]() {
        make("Obj");
        make("Other");
    });
    auto obj = featureOf(doc(), "Obj");
    auto other = featureOf(doc(), "Other");
    ASSERT_TRUE(obj && other);
    const App::TransactionalObject* which = nullptr;
    int64_t prop = 0;

    {
        SCOPED_TRACE("a recompute's write, then one by hand");
        App::Transaction earlier, later;
        {
            App::TransactionRecomputing recomputing;
            earlier.addObjectChange(obj, &obj->Integer);
        }
        later.addObjectChange(obj, &obj->Integer);
        ASSERT_TRUE(earlier.recomputesOnly());
        ASSERT_FALSE(earlier.wroteOutsideRecompute(obj));
        ASSERT_FALSE(later.recomputesOnly());
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_FALSE(earlier.recomputesOnly()) << "a write by hand is in it";
        EXPECT_TRUE(earlier.wroteOutsideRecompute(obj));
        EXPECT_FALSE(earlier.holdsRecomputes());
    }
    {
        SCOPED_TRACE("a result, then a write by hand");
        App::Transaction earlier, later;
        {
            App::TransactionDerived derived(obj);
            earlier.addObjectChange(obj, &obj->Float);
        }
        later.addObjectChange(obj, &obj->Float);
        ASSERT_TRUE(earlier.derivedOnly());
        ASSERT_FALSE(earlier.handWrite(which, prop));
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_FALSE(earlier.derivedOnly());
        EXPECT_FALSE(earlier.recomputesOnly());
        EXPECT_TRUE(earlier.handWrite(which, prop)) << "the one write by hand";
        EXPECT_EQ(which, obj);
    }
    {
        SCOPED_TRACE("a recompute's in both: a recompute's");
        App::Transaction earlier, later;
        {
            App::TransactionRecomputing recomputing;
            earlier.addObjectChange(obj, &obj->Integer);
            later.addObjectChange(obj, &obj->Integer);
        }
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_TRUE(earlier.recomputesOnly());
        EXPECT_FALSE(earlier.wroteOutsideRecompute(obj));
    }
    {
        SCOPED_TRACE("followed another value, then a result: nobody's decision");
        App::Transaction earlier, later;
        {
            App::TransactionFollowing following;
            earlier.addObjectChange(obj, &obj->Float);
        }
        {
            App::TransactionDerived derived(obj);
            later.addObjectChange(obj, &obj->Float);
        }
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_FALSE(earlier.handWrite(which, prop));
        EXPECT_EQ(which, nullptr) << "no write by hand in it";
        EXPECT_FALSE(earlier.derivedOnly()) << "kept as a value set by hand is";
    }
    {
        SCOPED_TRACE("a result, then followed: nobody's decision");
        App::Transaction earlier, later;
        {
            App::TransactionDerived derived(obj);
            earlier.addObjectChange(obj, &obj->Float);
        }
        {
            App::TransactionFollowing following;
            later.addObjectChange(obj, &obj->Float);
        }
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_FALSE(earlier.handWrite(which, prop));
        EXPECT_EQ(which, nullptr) << "no write by hand in it";
        EXPECT_FALSE(earlier.derivedOnly()) << "the later write was no result";
    }
    {
        SCOPED_TRACE("what only the later step wrote comes over with what it said");
        App::Transaction earlier, later;
        {
            App::TransactionRecomputing recomputing;
            earlier.addObjectChange(obj, &obj->Integer);
        }
        later.addObjectChange(other, &other->Integer);
        ASSERT_TRUE(earlier.absorb(later));
        EXPECT_FALSE(earlier.recomputesOnly());
        EXPECT_FALSE(earlier.wroteOutsideRecompute(obj));
        EXPECT_TRUE(earlier.wroteOutsideRecompute(other));
    }
}

// The other side of the join, a guard, green before and after: a value that
// followed another in the user's step and is a recompute's result in the
// step between is nobody's decision in both, and stays so joined. Counted as
// written by hand, the step would hold two such writes and the third quick
// commit would no longer fold into it (sec 37.4 P4: a drag).
TEST_F(TransactionLogTest, aRunWithAFollowedValueAndAResultBetweenStillFolds)
{
    const long window = App::DocumentParams::getTransactionLogCoalesceSeconds();
    App::DocumentParams::setTransactionLogCoalesceSeconds(60);
    edit(doc(), "create", [&]() { make("Obj"); });
    auto obj = featureOf(doc(), "Obj");
    doc()->recompute();
    doc()->commitImplicitTransaction();
    const int undos = doc()->getAvailableUndos();
    const long was = obj->Integer.getValue();
    const double followedWas = obj->Float.getValue();

    for (int i = 1; i <= 5; ++i) {
        SCOPED_TRACE(i);
        doc()->openTransaction("Drag");
        obj->Integer.setValue(i);
        {
            App::TransactionFollowing following;
            obj->Float.setValue(i * 1.5);
        }
        doc()->commitTransaction();
        {
            // as a recompute's own step after the commit: a result
            App::TransactionDerived derived(obj);
            obj->Float.setValue(i * 1.5 + 0.25);
            doc()->commitImplicitTransaction();
        }
        EXPECT_EQ(doc()->getAvailableUndos(), undos + 1);
    }
    EXPECT_EQ(obj->Integer.getValue(), 5);
    EXPECT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_EQ(obj->Integer.getValue(), was);
    EXPECT_DOUBLE_EQ(obj->Float.getValue(), followedWas);
    App::DocumentParams::setTransactionLogCoalesceSeconds(window);
}

// 1027, a guard: four steps that each add an object -- made, two properties
// set, put on the page's list -- and are made by a recompute; all four
// undone and redone, three rounds, what waits made after each as the Gui
// does. A real document crashed at the first undo of the second round once
// the redo went through; that was a hidden document of a binder's and not
// this (register 1074), and the plain case is held here: each object is
// back by its name with its values, on the page's list, every round.
TEST_F(TransactionLogTest, anAddedObjectLivesThroughRoundsOfUndoAndRedo)
{
    edit(doc(), "create", [&]() {
        make("Page");
        make("Waits");
    });
    auto page = featureOf(doc(), "Page");
    auto waits = featureOf(doc(), "Waits");
    edit(doc(), "link", [&]() {
        waits->setExpression(
            App::ObjectIdentifier::parse(waits, "Integer"),
            std::shared_ptr<App::Expression>(App::Expression::parse(waits, "ConstraintInt + 1")));
    });
    doc()->recompute();
    doc()->commitImplicitTransaction();
    // one that waits with a change of its own, not made
    edit(doc(), "not made", [&]() { waits->ConstraintInt.setValue(10); });
    doc()->clearUndos();
    ASSERT_TRUE(waits->isTouched());

    const std::vector<std::string> names {"DimA", "DimB", "DimC", "DimD"};
    for (const auto& name : names) {
        edit(doc(), name.c_str(), [&]() {
            auto dim = make(name.c_str());
            dim->ConstraintInt.setValue(3);
            dim->Float.setValue(2.5);
            dim->setExpression(
                App::ObjectIdentifier::parse(dim, "Integer"),
                std::shared_ptr<App::Expression>(App::Expression::parse(dim, "ConstraintInt + 1")));
            auto views = page->LinkList.getValues();
            views.push_back(dim);
            page->LinkList.setValues(views);
        });
        doc()->recompute({featureOf(doc(), name.c_str())});
        doc()->commitImplicitTransaction();
        ASSERT_EQ(featureOf(doc(), name.c_str())->Integer.getValue(), 4);
    }
    const auto all = doc()->getObjects().size();
    ASSERT_EQ(page->LinkList.getValues().size(), 4U);

    for (int round = 1; round <= 3; ++round) {
        SCOPED_TRACE(round);
        for (std::size_t i = 0; i < names.size(); ++i) {
            SCOPED_TRACE("undo " + names[names.size() - 1 - i]);
            ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
            doc()->recomputeAfterUndo(true);
            doc()->commitImplicitTransaction();
            EXPECT_EQ(doc()->getObjects().size(), all - 1 - i);
            EXPECT_EQ(page->LinkList.getValues().size(), names.size() - 1 - i);
            EXPECT_EQ(featureOf(doc(), names[names.size() - 1 - i].c_str()), nullptr);
        }
        for (std::size_t i = 0; i < names.size(); ++i) {
            SCOPED_TRACE("redo " + names[i]);
            ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
            doc()->recomputeAfterUndo(true);
            doc()->commitImplicitTransaction();
            auto dim = featureOf(doc(), names[i].c_str());
            ASSERT_NE(dim, nullptr);
            EXPECT_EQ(dim->Integer.getValue(), 4);
            EXPECT_EQ(dim->Float.getValue(), 2.5);
            ASSERT_EQ(page->LinkList.getValues().size(), i + 1);
            EXPECT_EQ(page->LinkList.getValues().back(), dim);
        }
        EXPECT_EQ(doc()->getObjects().size(), all);
    }
}

// A redo through the log is one recompute at its end, however many steps
// ride on it, and an object that only stays in error brings on none.
TEST_F(TransactionLogTest, aRedoIsOneRecompute)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
        make("Bad");
    });
    auto a = featureOf(doc(), "A");
    auto b = featureOf(doc(), "B");
    auto bad = featureOf(doc(), "Bad");
    bad->ExceptionType.setValue(2);
    doc()->recompute();
    doc()->commitImplicitTransaction();
    ASSERT_TRUE(bad->isError());
    edit(doc(), "step", [&]() { a->Integer.setValue(1); });
    doc()->recompute();
    for (int i = 0; i < 2; ++i) {
        App::TransactionDerived derived(a);
        a->TypeOutput.setValue(100 + i);
        doc()->commitImplicitTransaction();
    }
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    b->Integer.setValue(3);   // a real change: from the log
    doc()->commitImplicitTransaction();
    ASSERT_TRUE(doc()->stepNeedsLog(false));

    const auto recomputes = [&]() {
        int count = 0;
        for (const auto& t : log().store().transactions())
            count += t.kind == "recompute";
        return count;
    };
    const bool param = App::DocumentParams::getRecomputeOnUndo();
    App::DocumentParams::setRecomputeOnUndo(true);
    const int before = recomputes();
    EXPECT_TRUE(doc()->redo()) << doc()->undoRefusal();
    EXPECT_EQ(recomputes(), before + 1);
    EXPECT_FALSE(doc()->recomputeAfterUndo()) << "Bad is in error, and nothing it reads moved";
    EXPECT_EQ(recomputes(), before + 1);
    EXPECT_TRUE(bad->isError());
    EXPECT_FALSE(a->isTouched());

    // Nor is it made again in one that others call for; the undo of its own
    // cause, or of what it reads, is what tries it again
    const long tried = bad->ExecCount.getValue();
    a->touch();
    EXPECT_TRUE(doc()->recomputeAfterUndo(true));
    EXPECT_FALSE(a->isTouched());
    EXPECT_EQ(bad->ExecCount.getValue(), tried);
    EXPECT_TRUE(bad->isError());
    App::DocumentParams::setRecomputeOnUndo(false);
    edit(doc(), "cured", [&]() { bad->ExceptionType.setValue(0); });
    doc()->recompute();
    ASSERT_FALSE(bad->isError());
    edit(doc(), "broken", [&]() { bad->ExceptionType.setValue(2); });
    doc()->recompute();
    ASSERT_TRUE(bad->isError());
    ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    EXPECT_FALSE(doc()->recomputeAfterUndo()) << "the preference is off";
    EXPECT_TRUE(doc()->recomputeAfterUndo(true)) << "asked for, and Bad was written";
    EXPECT_FALSE(bad->isError());
    App::DocumentParams::setRecomputeOnUndo(param);
}

// Sec 30.3 S.c, 30.10: each author has the steps it made. An undo takes
// the actor's newest step though another's lie above it -- through the log
// then, as a row of the actor's -- and a new step ends only its author's
// redo.
TEST_F(TransactionLogTest, eachAuthorUndoesItsOwnSteps)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
    });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 41);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 42);
    {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { featureOf(doc(), "A")->Integer.setValue(2); });
    }
    {
        App::ActorScope scope(bob);
        edit(doc(), "his", [&]() { featureOf(doc(), "B")->Integer.setValue(3); });
    }
    EXPECT_EQ(undosOf(doc(), nullptr), (Names {"create"}));
    EXPECT_EQ(undosOf(doc(), &alice), (Names {"hers"}));
    EXPECT_EQ(undosOf(doc(), &bob), (Names {"his"}));
    EXPECT_EQ(doc()->getAvailableUndos(), 1);

    // Hers is not the last thing written: through the log, and bob's stays.
    const int64_t hers = rowNamed(log(), "hers");
    {
        App::ActorScope scope(alice);
        EXPECT_TRUE(doc()->stepNeedsLog(true));
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 4711);
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 3);
    auto last = log().store().transactions().back();
    EXPECT_EQ(last.kind, "undo");
    EXPECT_EQ(last.inverts, hers);
    EXPECT_EQ(authorOf(log(), last.seq).name, "alice@example.com");
    EXPECT_EQ(undosOf(doc(), &alice), (Names {}));
    EXPECT_EQ(redosOf(doc(), &alice), (Names {"hers"}));
    EXPECT_EQ(undosOf(doc(), &bob), (Names {"his"}));
    EXPECT_EQ(redosOf(doc(), &bob), (Names {}));

    // His, with her undo written since: through the log too.
    {
        App::ActorScope scope(bob);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 4711);
    // And hers again, redone past his undo.
    {
        App::ActorScope scope(alice);
        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 2);
    last = log().store().transactions().back();
    EXPECT_EQ(last.kind, "redo");
    EXPECT_EQ(authorOf(log(), last.seq).name, "alice@example.com");
    EXPECT_EQ(undosOf(doc(), &alice), (Names {"hers"}));
    EXPECT_EQ(redosOf(doc(), &bob), (Names {"his"}));

    // A new step of hers ends her redo, not his.
    {
        App::ActorScope scope(alice);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_EQ(doc()->getAvailableRedoNames(), (Names {"hers"}));
        edit(doc(), "hers anew", [&]() { featureOf(doc(), "A")->Integer.setValue(9); });
        EXPECT_EQ(doc()->getAvailableRedoNames(), (Names {}));
        EXPECT_EQ(doc()->getAvailableUndoNames(), (Names {"hers anew"}));
    }
    EXPECT_EQ(redosOf(doc(), &bob), (Names {"his"}));
    {
        App::ActorScope scope(bob);
        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 3);
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 9);

    // The desktop's own step made both objects, and both have been written
    // since: refused, saying so, and nothing moves (sec 30.4 P2).
    const auto rows = log().store().transactions().size();
    EXPECT_FALSE(doc()->undo());
    EXPECT_NE(doc()->undoRefusal().find("changed since"), std::string::npos)
        << doc()->undoRefusal();
    EXPECT_EQ(log().store().transactions().size(), rows);
    EXPECT_EQ(undosOf(doc(), nullptr), (Names {"create"}));
    EXPECT_TRUE(featureOf(doc(), "A"));
}

// Sec 30.4 P2: an undo of a step someone else has since written over is
// refused. Once that someone takes their own step back the document is in
// the state the first step left, and it is undone from its copies.
TEST_F(TransactionLogTest, anUndoOverAnothersWriteIsRefused)
{
    edit(doc(), "create", [&]() { make("A"); });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 51);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 52);
    {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { featureOf(doc(), "A")->Integer.setValue(2); });
    }
    {
        App::ActorScope scope(bob);
        edit(doc(), "his over hers", [&]() { featureOf(doc(), "A")->Integer.setValue(5); });
    }
    const int64_t his = rowNamed(log(), "his over hers");
    EXPECT_GT(his, 0);
    {
        App::ActorScope scope(alice);
        EXPECT_FALSE(doc()->undo());
        // the step in the way by its name, not its row (register 645)
        EXPECT_NE(doc()->undoRefusal().find("by \"his over hers\""), std::string::npos)
            << doc()->undoRefusal();
        EXPECT_EQ(doc()->getAvailableUndoNames(), (Names {"hers"}));
        EXPECT_EQ(doc()->getAvailableRedoNames(), (Names {}));
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 5);
    {
        App::ActorScope scope(bob);
        EXPECT_FALSE(doc()->stepNeedsLog(true));   // his is the last thing written
        ASSERT_TRUE(doc()->undo());
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 2);
    {
        App::ActorScope scope(alice);
        EXPECT_FALSE(doc()->stepNeedsLog(true));   // the state hers left
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
        EXPECT_TRUE(doc()->undoRefusal().empty());
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 4711);
    // And back up, each its own, from copies all the way.
    {
        App::ActorScope scope(alice);
        EXPECT_FALSE(doc()->stepNeedsLog(false));
        ASSERT_TRUE(doc()->redo());
    }
    {
        App::ActorScope scope(bob);
        EXPECT_FALSE(doc()->stepNeedsLog(false));
        ASSERT_TRUE(doc()->redo());
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 5);
}

// Sec 30.10 item 6: steps made again from the rows -- a switch away and
// back here -- are their rows' authors', undone and redone ones too.
TEST_F(TransactionLogTest, stepsRebuiltFromTheRowsKeepTheirAuthors)
{
    edit(doc(), "create", [&]() {
        make("A");
        make("B");
    });
    const App::Actor alice = actor(App::Actor::Verified, "alice@example.com", 61);
    const App::Actor bob = actor(App::Actor::Invited, "bob", 62);
    {
        App::ActorScope scope(alice);
        edit(doc(), "hers", [&]() { featureOf(doc(), "A")->Integer.setValue(2); });
        edit(doc(), "hers too", [&]() { featureOf(doc(), "A")->Integer.setValue(3); });
    }
    {
        App::ActorScope scope(bob);
        edit(doc(), "his", [&]() { featureOf(doc(), "B")->Integer.setValue(7); });
    }
    {
        App::ActorScope scope(alice);
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();   // past his, through the log
    }
    doc()->createBranch("side");
    ASSERT_TRUE(doc()->switchBranch("main"));

    EXPECT_EQ(undosOf(doc(), nullptr), (Names {"create"}));
    EXPECT_EQ(undosOf(doc(), &alice), (Names {"hers"}));
    EXPECT_EQ(redosOf(doc(), &alice), (Names {"hers too"}));
    EXPECT_EQ(undosOf(doc(), &bob), (Names {"his"}));
    EXPECT_EQ(redosOf(doc(), &bob), (Names {}));
    // The last thing written was her undo: its redo step is where the
    // document stands, his step is not.
    {
        App::ActorScope scope(alice);
        EXPECT_FALSE(doc()->stepNeedsLog(false));
    }
    {
        App::ActorScope scope(bob);
        EXPECT_TRUE(doc()->stepNeedsLog(true));
        ASSERT_TRUE(doc()->undo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "B")->Integer.getValue(), 4711);
    {
        App::ActorScope scope(alice);
        ASSERT_TRUE(doc()->redo()) << doc()->undoRefusal();
    }
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
}

// Sec 30.3 S.e: a row is known by its session's uuid and its ordinal there,
// which a copy of the file keeps where `seq` does not: two copies number on
// from the same seq for different rows. Two files are one history when they
// hold a row in common, and the base of a fork is the newest such row.
TEST_F(TransactionLogTest, aRowIsKnownAcrossCopiesOfItsFile)
{
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    edit(doc(), "two", [&]() { featureOf(doc(), "Obj")->Integer.setValue(2); });
    const std::string path = tmp() + "txnlog-fork-ours.TStd";
    const std::string fork = tmp() + "txnlog-fork-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    // Someone copies the file as it is now, and both go on.
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));
    log().flush();
    const int64_t atCopy = log().lastSeq();
    edit(doc(), "ours", [&]() { featureOf(doc(), "Obj")->Integer.setValue(3); });
    edit(doc(), "ours too", [&]() { featureOf(doc(), "Obj")->Integer.setValue(4); });

    // Every row has an identity, and no two the same.
    auto& store = log().store();
    std::set<std::pair<std::string, int64_t>> seen;
    for (const auto& t : store.transactions()) {
        App::LogRowId id;
        ASSERT_TRUE(store.rowId(t.seq, id)) << t.seq;
        EXPECT_EQ(id.ordinal, t.ordinal);
        EXPECT_TRUE(seen.emplace(id.session, id.ordinal).second) << t.seq;
        EXPECT_EQ(store.findRow(id), t.seq);
    }

    std::string reason;
    auto theirs = App::FileHistory::openFile(fork, &reason);
    ASSERT_TRUE(theirs) << reason;
    App::Document* other = App::Document::openFileVersion(theirs, theirs->fileVersion(), false);
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs", [&]() { featureOf(other, "Obj")->Integer.setValue(9); });
    auto otherLog = other->getTransactionLog();
    ASSERT_TRUE(otherLog);
    auto& otherStore = otherLog->store();

    // The rows each made after the copy share their numbers and nothing
    // else.
    int64_t theirRow = 0;
    for (const auto& t : otherStore.transactions()) {
        if (t.name == "theirs")
            theirRow = t.seq;
    }
    ASSERT_GT(theirRow, atCopy);
    App::LogRowId theirId;
    ASSERT_TRUE(otherStore.rowId(theirRow, theirId));
    EXPECT_EQ(store.findRow(theirId), 0) << "a row made in the copy is not one of ours";
    App::LogRowId ourId;
    if (store.rowId(theirRow, ourId))
        EXPECT_FALSE(ourId == theirId) << "the same seq, another row";

    // The base: the newest row both hold, which is where the copy was made.
    int64_t ours = 0;
    const int64_t base = App::TransactionLogCore::of(doc()->getFileHistory())
                             .forkBase(otherStore, otherLog->head(), ours);
    EXPECT_GT(base, 0);
    EXPECT_EQ(ours, base) << "the rows before the copy keep their numbers in both";
    EXPECT_LE(base, atCopy);
    App::LogRowId a, b;
    ASSERT_TRUE(store.rowId(ours, a));
    ASSERT_TRUE(otherStore.rowId(base, b));
    EXPECT_TRUE(a == b);
    // Nothing either made since is at or below it, and "two" is.
    for (const auto& t : store.transactions()) {
        if (t.name == "ours" || t.name == "ours too")
            EXPECT_GT(t.seq, ours);
        if (t.name == "two")
            EXPECT_LE(t.seq, ours);
    }
    EXPECT_GT(theirRow, base);
    // The other way round finds the same row.
    int64_t back = 0;
    EXPECT_EQ(App::TransactionLogCore::of(other->getFileHistory())
                  .forkBase(store, log().head(), back),
              ours);
    EXPECT_EQ(back, base);

    // A history that shares nothing is not one history.
    App::DocumentParams::setTransactionLog(1);
    App::Document* stranger = App::GetApplication().newDocument("txnlogStranger", "stranger");
    stranger->setUndoMode(1);
    edit(stranger, "alone", [&]() { stranger->addObject("App::FeatureTest", "X"); });
    auto strangerLog = stranger->getTransactionLog();
    ASSERT_TRUE(strangerLog);
    int64_t none = 7;
    EXPECT_EQ(App::TransactionLogCore::of(doc()->getFileHistory())
                  .forkBase(strangerLog->store(), strangerLog->head(), none),
              0);
    EXPECT_EQ(none, 0);

    App::GetApplication().closeDocument("txnlogStranger");
    App::GetApplication().closeDocument(otherName.c_str());
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aForkIsImportedAsABranch)
{
    // Sec 30.13, 30.14 (S.f): the copy's rows after the newest row both
    // files hold come in as a branch here, each under the author and the
    // identity it had; what the copy made comes under ids of this file,
    // and under a new name where its own is taken.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() {
        make("Obj")->Integer.setValue(1);
        make("Gone");
    });
    const std::string path = tmp() + "txnlog-import-ours.TStd";
    const std::string fork = tmp() + "txnlog-import-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));

    // This file goes on: a value, and an object under a name the copy
    // gives to one of its own.
    edit(doc(), "ours", [&]() {
        featureOf(doc(), "Obj")->String.setValue("ours");
        make("New")->Integer.setValue(100);
    });
    const long ourNew = featureOf(doc(), "New")->getID();

    // The copy goes on, elsewhere.
    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs", [&]() { featureOf(other, "Obj")->Integer.setValue(9); });
    edit(other, "theirs made", [&]() {
        auto made = static_cast<App::FeatureTest*>(other->addObject("App::FeatureTest", "New"));
        made->Integer.setValue(7);
        featureOf(other, "Obj")->Link.setValue(made);
    });
    // A version the copy names on the way (F5).
    const int64_t milestone = other->snapshotToLog();
    ASSERT_GT(milestone, 0);
    ASSERT_TRUE(other->getTransactionLog()->store().nameVersion(milestone, "milestone"));
    edit(other, "theirs removed", [&]() { other->removeObject("Gone"); });
    std::map<std::string, App::LogRowId> theirIds;
    {
        auto otherLog = other->getTransactionLog();
        ASSERT_TRUE(otherLog);
        auto& otherStore = otherLog->store();
        for (const auto& t : otherStore.transactions()) {
            if (t.name.rfind("theirs", 0) == 0)
                ASSERT_TRUE(otherStore.rowId(t.seq, theirIds[t.name])) << t.name;
        }
    }
    ASSERT_EQ(theirIds.size(), 3u);
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    // What the copy offers: the branch its file reopens on, three
    // operations past the row both hold.
    const auto offered = doc()->forkBranches(fork);
    ASSERT_FALSE(offered.empty());
    int current = 0;
    for (const auto& b : offered) {
        if (!b.current)
            continue;
        ++current;
        EXPECT_GT(b.base, 0);
        EXPECT_EQ(b.ahead, 3u);
    }
    EXPECT_EQ(current, 1);

    log().flush();
    const int64_t headBefore = log().head();
    const size_t docsBefore = App::GetApplication().getDocuments().size();
    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.rows, 3u);
    EXPECT_FALSE(result.extended);
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    EXPECT_EQ(result.branch, "txnlog-import-theirs");
    EXPECT_GT(result.seq, 0);
    // This document did not move, and the one the rows were replayed in
    // is gone.
    EXPECT_EQ(log().head(), headBefore);
    EXPECT_EQ(App::GetApplication().getDocuments().size(), docsBefore);
    EXPECT_EQ(App::GetApplication().getActiveDocument(), doc());
    EXPECT_FALSE(featureOf(doc(), "Obj")->Link.getValue());
    // P4: the copy's New is not this file's New.
    ASSERT_EQ(result.renamed.size(), 1u);
    const std::string theirNew = result.renamed.begin()->second;
    EXPECT_EQ(result.renamed.begin()->first, "New");
    EXPECT_NE(theirNew, "New");

    auto& store = log().store();
    App::LogBranch branch;
    ASSERT_TRUE(store.findBranch(result.branch, branch));
    EXPECT_EQ(branch.fromSeq, result.base);
    std::map<int64_t, App::LogSession> sessions;
    for (const auto& s : store.sessions())
        sessions[s.id] = s;
    std::map<int64_t, App::LogUser> users;
    for (const auto& u : store.users())
        users[u.id] = u;
    std::vector<std::string> names;
    long newId = 0;
    int records = 0;
    for (const auto& t : store.chain(branch.head, result.base + 1)) {
        if (t.kind == "import") {
            // The import's own record is this process's.
            EXPECT_EQ(t.seq, result.seq);
            EXPECT_EQ(users[sessions[t.session].user].kind, "local");
            ++records;
            continue;
        }
        if (store.ops(t.seq).empty())
            continue;   // the tip left as a version
        names.push_back(t.name);
        // F3: the row is the copy's own; F4: so is its author.
        App::LogRowId id;
        ASSERT_TRUE(store.rowId(t.seq, id)) << t.name;
        ASSERT_TRUE(theirIds.count(t.name)) << t.name;
        EXPECT_TRUE(id == theirIds[t.name]) << t.name;
        const App::LogUser& author = users[sessions[t.session].user];
        EXPECT_EQ(author.kind, "fork") << t.name;
        EXPECT_NE(author.name.find("txnlog-import-theirs"), std::string::npos) << author.name;
        EXPECT_GT(sessions[t.session].closed, 0);
        for (const auto& o : store.ops(t.seq)) {
            if (o.op == "create") {
                EXPECT_EQ(o.cname, theirNew);
                newId = o.cid;
            }
        }
    }
    EXPECT_EQ(records, 1);
    // F5: the version the copy named is a version of the branch, taken
    // where the copy took it -- its New made, its Gone not yet removed.
    EXPECT_EQ(result.versions, 1u);
    {
        int found = 0;
        for (const auto& v : store.versions()) {
            if (v.name != "milestone")
                continue;
            ++found;
            EXPECT_EQ(v.branch, branch.id);
            EXPECT_EQ(v.kind, "named");
            int64_t made = 0;
            int64_t removed = 0;
            for (const auto& t : store.chain(branch.head, result.base + 1)) {
                if (t.name == "theirs made")
                    made = t.seq;
                if (t.name == "theirs removed")
                    removed = t.seq;
            }
            EXPECT_GE(v.seq, made);
            EXPECT_LT(v.seq, removed);
        }
        EXPECT_EQ(found, 1);
    }
    ASSERT_EQ(names.size(), 3u);
    EXPECT_EQ(names[0], "theirs");
    EXPECT_EQ(names[1], "theirs made");
    EXPECT_EQ(names[2], "theirs removed");
    EXPECT_GT(newId, 0);
    EXPECT_NE(newId, ourNew);

    // The merge is 28's: both moved, nothing conflicts.
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_GT(merged.seq, 0);
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 9);
    EXPECT_STREQ(featureOf(doc(), "Obj")->String.getValue(), "ours");
    ASSERT_TRUE(featureOf(doc(), "New"));
    EXPECT_EQ(featureOf(doc(), "New")->Integer.getValue(), 100);
    ASSERT_TRUE(featureOf(doc(), theirNew.c_str()));
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->Integer.getValue(), 7);
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->getID(), newId);
    // The link the copy set names its own New, under the name it has here.
    EXPECT_EQ(featureOf(doc(), "Obj")->Link.getValue(), featureOf(doc(), theirNew.c_str()));
    EXPECT_FALSE(doc()->getObject("Gone"));

    // F7: the copy goes on, and a second import continues the branch from
    // the last row brought over.
    other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs again", [&]() { featureOf(other, "New")->Integer.setValue(8); });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());
    const auto again = doc()->importFork(fork);
    EXPECT_TRUE(again.extended);
    EXPECT_EQ(again.branch, result.branch);
    EXPECT_EQ(again.rows, 1u) << again.reason;
    EXPECT_EQ(again.stoppedAt, 0) << again.reason;
    EXPECT_TRUE(again.renamed.empty());
    const auto more = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(more.unresolved.empty());
    // The copy's New, still: its id here was kept across the imports.
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->Integer.getValue(), 8);
    EXPECT_EQ(featureOf(doc(), "New")->Integer.getValue(), 100);
    // And nothing new is nothing done.
    const auto none = doc()->importFork(fork);
    EXPECT_EQ(none.rows, 0u);
    EXPECT_EQ(none.seq, 0);

    // A file that shares nothing is refused.
    App::DocumentParams::setTransactionLog(2);
    App::Document* stranger = App::GetApplication().newDocument("txnlogStranger", "stranger");
    stranger->setUndoMode(1);
    edit(stranger, "alone", [&]() { stranger->addObject("App::FeatureTest", "X"); });
    const std::string strange = tmp() + "txnlog-import-stranger.TStd";
    Base::FileInfo(strange).deleteFile();
    ASSERT_TRUE(stranger->saveAs(strange.c_str()));
    App::GetApplication().closeDocument("txnlogStranger");
    App::GetApplication().setActiveDocument(doc());
    EXPECT_THROW(doc()->importFork(fork, "no-such-branch"), Base::Exception);

    // A file that shares nothing is not refused (sec 30.22): what it is
    // comes as an independent branch, one that hangs off no row, and is
    // merged by what the two hold -- its object beside this file's.
    for (const auto& b : doc()->forkBranches(strange)) {
        if (b.current) {
            EXPECT_TRUE(b.independent);
            EXPECT_EQ(b.base, 0);
            EXPECT_EQ(b.ahead, 1u);
        }
    }
    const auto alone = doc()->importFork(strange);
    EXPECT_TRUE(alone.independent);
    EXPECT_EQ(alone.base, 0);
    EXPECT_EQ(alone.rows, 1u) << alone.reason;
    EXPECT_EQ(alone.stoppedAt, 0) << alone.reason;
    EXPECT_EQ(alone.branch, "txnlog-import-stranger");
    App::LogBranch apart;
    ASSERT_TRUE(store.findBranch(alone.branch, apart));
    EXPECT_EQ(apart.fromSeq, 0);
    {
        const auto chain = store.chain(apart.head);
        ASSERT_FALSE(chain.empty());
        EXPECT_EQ(chain.front().parent, 0);
    }
    const size_t objects = doc()->getObjects().size();
    const auto joined = doc()->mergeBranch(alone.branch);
    EXPECT_GT(joined.seq, 0);
    EXPECT_TRUE(joined.unresolved.empty());
    EXPECT_TRUE(doc()->getObject("X"));
    EXPECT_EQ(doc()->getObjects().size(), objects + 1);
    EXPECT_EQ(featureOf(doc(), "New")->Integer.getValue(), 100);
    // Brought again, unchanged: nothing.
    EXPECT_EQ(doc()->importFork(strange).rows, 0u);

    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    Base::FileInfo(strange).deleteFile();
}

TEST_F(TransactionLogTest, aForkImportTakesTheBranchAskedForAndTheFilesItNames)
{
    // Sec 30.14 F6: a copy with branches of its own gives the one that is
    // asked for, each to a branch of its own here; and a value that names
    // a file brings the file (sec 30.15).
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-import2-ours.TStd";
    const std::string fork = tmp + "txnlog-import2-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));

    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    ASSERT_GT(other->createBranch("side"), 0);
    edit(other, "theirs side", [&]() { featureOf(other, "Obj")->Integer.setValue(5); });
    ASSERT_TRUE(other->switchBranch("main"));
    const std::string bytes = blobText(-1);
    edit(other, "theirs file", [&]() {
        auto obj = other->getObject("Obj");
        ASSERT_TRUE(obj->addDynamicProperty("App::PropertyFileIncluded", "File"));
        const std::string src = tmp + "txnlog-import2-blob.txt";
        {
            Base::ofstream out(Base::FileInfo(src), std::ios::out | std::ios::binary);
            out << bytes;
        }
        static_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
            ->setValue(src.c_str(), "data.txt");
        Base::FileInfo(src).deleteFile();
    });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    // Both branches are offered, the one the file reopens on marked.
    std::map<std::string, App::Document::ForkBranch> offered;
    for (const auto& b : doc()->forkBranches(fork))
        offered[b.name] = b;
    ASSERT_TRUE(offered.count("main"));
    ASSERT_TRUE(offered.count("side"));
    EXPECT_TRUE(offered["main"].current);
    EXPECT_FALSE(offered["side"].current);
    EXPECT_GT(offered["main"].base, 0);
    EXPECT_EQ(offered["side"].base, offered["main"].base);
    EXPECT_EQ(offered["main"].ahead, 1u);
    EXPECT_EQ(offered["side"].ahead, 1u);

    // None named: the one its file reopens on, to a branch named after
    // the file.
    const auto first = doc()->importFork(fork);
    EXPECT_EQ(first.from, "main");
    EXPECT_EQ(first.branch, "txnlog-import2-theirs");
    EXPECT_EQ(first.rows, 1u) << first.reason;
    EXPECT_EQ(first.stoppedAt, 0) << first.reason;
    // The other, asked for by name: a branch of its own, named for both.
    const auto second = doc()->importFork(fork, "side");
    EXPECT_EQ(second.from, "side");
    EXPECT_EQ(second.branch, "txnlog-import2-theirs@side");
    EXPECT_FALSE(second.extended);
    EXPECT_EQ(second.rows, 1u) << second.reason;
    EXPECT_EQ(second.base, first.base);
    auto& store = log().store();
    for (const auto& name : {first.branch, second.branch}) {
        App::LogBranch b;
        ASSERT_TRUE(store.findBranch(name, b)) << name;
        std::vector<std::string> names;
        for (const auto& t : store.chain(b.head, first.base + 1)) {
            if (!store.ops(t.seq).empty())
                names.push_back(t.name);
        }
        ASSERT_EQ(names.size(), 1u) << name;
        EXPECT_EQ(names[0], name == first.branch ? "theirs file" : "theirs side");
    }

    // Each merged when asked: the file with its content, then the value.
    const auto merged = doc()->mergeBranch(first.branch);
    EXPECT_TRUE(merged.unresolved.empty());
    auto obj = doc()->getObject("Obj");
    ASSERT_TRUE(obj);
    auto file = dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"));
    ASSERT_TRUE(file);
    EXPECT_EQ(readFile(file->getValue()), bytes);
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 1);
    const auto side = doc()->mergeBranch(second.branch);
    EXPECT_TRUE(side.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 5);
    file = dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"));
    ASSERT_TRUE(file);
    EXPECT_EQ(readFile(file->getValue()), bytes);

    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

namespace {

/// The warnings the console is sent, kept.
class WarningsHeard: public Base::ILogger
{
public:
    WarningsHeard()
    {
        bErr = bMsg = bLog = bCritical = bNotification = false;
        Base::Console().AttachObserver(this);
    }
    ~WarningsHeard() override
    {
        Base::Console().DetachObserver(this);
    }
    void SendLog(const std::string&, const std::string& msg, Base::LogStyle level,
                 Base::IntendedRecipient, Base::ContentType) override
    {
        if (level == Base::LogStyle::Warning)
            said.push_back(msg);
    }
    const char* Name() override
    {
        return "TxnLogWarningsHeard";
    }
    size_t saying(const char* what) const
    {
        size_t n = 0;
        for (const auto& m : said)
            n += m.find(what) != std::string::npos;
        return n;
    }
    std::vector<std::string> said;
};

} // namespace

TEST_F(TransactionLogTest, aVersionOpenedWaitsForNoHistoryFile)
{
    // Sec 30.37: a version taken after a save says, in its Document.xml,
    // which history file the document carried then -- and carries none
    // (sec 27.29). Opened as a document, or read for an import's replay, it
    // waited for that file and the blob store said one was missing.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-nohist-ours.TStd";
    const std::string fork = tmp + "txnlog-nohist-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    log().flush();
    int64_t saved = 0;
    for (const auto& v : log().store().versions())
        saved = std::max(saved, v.num);
    ASSERT_GT(saved, 0);
    // A save's version names the history file that save wrote. The next
    // save writes another, and the first is nobody's any more.
    edit(doc(), "two", [&]() { featureOf(doc(), "Obj")->Integer.setValue(2); });
    ASSERT_TRUE(doc()->save());
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));
    edit(doc(), "three", [&]() { featureOf(doc(), "Obj")->String.setValue("ours"); });
    ASSERT_TRUE(doc()->save());

    WarningsHeard heard;
    App::Document* version = doc()->openVersion(saved, false);
    ASSERT_TRUE(version);
    ASSERT_NE(version, doc());
    ASSERT_TRUE(featureOf(version, "Obj"));
    EXPECT_EQ(featureOf(version, "Obj")->Integer.getValue(), 1);
    EXPECT_EQ(heard.saying("is missing from the document"), 0u)
        << (heard.said.empty() ? std::string() : heard.said.front());
    const std::string versionName = version->getName();
    App::GetApplication().closeDocument(versionName.c_str());
    App::GetApplication().setActiveDocument(doc());
    heard.said.clear();

    // An import reads such a version to replay the copy's rows from.
    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs", [&]() { featureOf(other, "Obj")->Integer.setValue(3); });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());
    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.rows, 1u) << result.reason;
    EXPECT_EQ(heard.saying("is missing from the document"), 0u)
        << (heard.said.empty() ? std::string() : heard.said.front());
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aCopyThatTookFromThisFileNamesItsObjects)
{
    // Sec 30.33: a copy that has taken this file's rows holds this file's
    // objects under ids of its own, and names them so in every row it
    // writes after. Which numbers those are is chance -- here they are made
    // to be the worst there is: the copy's id for each object is this
    // file's id for another. Its edit and its removal are of the objects
    // they were made on.
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->setLastObjectId(6000);
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-round-ours.TStd";
    const std::string fork = tmp + "txnlog-round-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));

    edit(doc(), "ours made", [&]() {
        make("Mine")->Integer.setValue(10);
        make("Gone")->Integer.setValue(20);
        make("Other")->Integer.setValue(30);
    });
    const long mine = featureOf(doc(), "Mine")->getID();
    const long gone = featureOf(doc(), "Gone")->getID();
    const long kept = featureOf(doc(), "Other")->getID();
    ASSERT_EQ(gone, mine + 1);
    ASSERT_EQ(kept, mine + 2);
    ASSERT_TRUE(doc()->save());

    // The copy takes them: nothing of its own, so the rows as they are.
    // Its counter is one past this file's, so each lands on the next.
    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    std::string otherName = other->getName();
    other->setUndoMode(1);
    other->getFileHistory().noteObjectId(mine);
    const auto took = other->importFork(path);
    ASSERT_EQ(took.stoppedAt, 0) << took.reason;
    ASSERT_EQ(took.rows, 1u);
    const auto into = other->mergeBranch(took.branch);
    ASSERT_TRUE(into.unresolved.empty());
    ASSERT_TRUE(featureOf(other, "Mine"));
    ASSERT_EQ(featureOf(other, "Mine")->getID(), gone);
    ASSERT_EQ(featureOf(other, "Gone")->getID(), kept);
    edit(other, "theirs changed", [&]() { featureOf(other, "Mine")->Integer.setValue(11); });
    edit(other, "theirs removed", [&]() { other->removeObject("Gone"); });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    edit(doc(), "ours again", [&]() { featureOf(doc(), "Mine")->String.setValue("ours"); });
    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    EXPECT_EQ(result.rows, 2u);
    EXPECT_TRUE(result.renamed.empty());
    auto& store = log().store();
    App::LogBranch branch;
    ASSERT_TRUE(store.findBranch(result.branch, branch));
    int sets = 0;
    int removes = 0;
    for (const auto& t : store.chain(branch.head, result.base + 1)) {
        for (const auto& o : store.ops(t.seq)) {
            EXPECT_NE(o.op, "create") << t.name;
            // A removal's row says what the object's values were, too.
            if (o.op == "set" && o.prop == "Integer" && t.name == "theirs changed") {
                EXPECT_EQ(o.cid, mine) << t.name;
                ++sets;
            }
            else if (o.op == "set") {
                EXPECT_EQ(o.cid, gone) << t.name;
            }
            if (o.op == "remove") {
                EXPECT_EQ(o.cid, gone) << t.name;
                ++removes;
            }
        }
    }
    EXPECT_EQ(sets, 1);
    EXPECT_EQ(removes, 1);
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(merged.unresolved.empty());
    ASSERT_TRUE(featureOf(doc(), "Mine"));
    EXPECT_EQ(featureOf(doc(), "Mine")->getID(), mine);
    EXPECT_EQ(featureOf(doc(), "Mine")->Integer.getValue(), 11);
    EXPECT_STREQ(featureOf(doc(), "Mine")->String.getValue(), "ours");
    EXPECT_FALSE(doc()->getObject("Gone"));
    ASSERT_TRUE(featureOf(doc(), "Other"));
    EXPECT_EQ(featureOf(doc(), "Other")->getID(), kept);
    EXPECT_EQ(featureOf(doc(), "Other")->Integer.getValue(), 30);
    EXPECT_EQ(doc()->getObjects().size(), 3u);

    // Both change one value of it: that is a conflict, and is said.
    other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs again", [&]() { featureOf(other, "Mine")->Integer.setValue(12); });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());
    edit(doc(), "ours too", [&]() { featureOf(doc(), "Mine")->Integer.setValue(13); });
    const auto again = doc()->importFork(fork);
    EXPECT_EQ(again.stoppedAt, 0) << again.reason;
    EXPECT_EQ(again.rows, 1u);
    EXPECT_TRUE(again.extended);
    const auto refused = doc()->mergeBranch(again.branch);
    ASSERT_EQ(refused.unresolved.size(), 1u);
    EXPECT_EQ(refused.unresolved.front().key, "Mine.Integer");
    EXPECT_EQ(featureOf(doc(), "Mine")->Integer.getValue(), 13);
    const auto picked = doc()->mergeBranch(again.branch, {{"Mine.Integer", "theirs"}});
    EXPECT_TRUE(picked.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), "Mine")->Integer.getValue(), 12);
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aSentFileIsThereAfterACrash)
{
    // Sec 30.29, 30.38: a file kept in the log is a row and a blob, and
    // both are down before the call returns. What a crash leaves behind
    // recovers with the file waiting, its bytes as they came.
    doc()->openTransaction("create");
    make("Obj")->Integer.setValue(1);
    doc()->commitTransaction();
    std::string bytes;
    for (int i = 0; i < 5000; ++i)
        bytes += static_cast<char>((i * 31 + 7) & 0xff);
    const int64_t kept = doc()->keepSentFile(bytes, "sent.TStd", "lei", "invited");
    ASSERT_GT(kept, 0);
    doc()->openTransaction("after");
    featureOf(doc(), "Obj")->Integer.setValue(2);
    doc()->commitTransaction();
    log().flush();

    const std::string crashed = tmp() + "txnlog-crashed-sent";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = doc()->TransientDir.getStrValue() + "/" + sub;
        const std::string to = crashed + "/" + sub;
        Base::FileInfo(to).createDirectories();
        if (!Base::FileInfo(from).isDir())
            continue;
        for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
            if (file.isFile())
                file.copyTo((to + "/" + file.fileName()).c_str());
        }
    }
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    const std::string name = recovered->getName();
    ASSERT_TRUE(featureOf(recovered, "Obj"));
    EXPECT_EQ(featureOf(recovered, "Obj")->Integer.getValue(), 2);
    const auto held = recovered->sentFiles();
    ASSERT_EQ(held.size(), 1u);
    EXPECT_EQ(held.front().name, "sent.TStd");
    EXPECT_EQ(held.front().sender, "lei");
    EXPECT_EQ(held.front().senderKind, "invited");
    EXPECT_EQ(held.front().size, static_cast<int64_t>(bytes.size()));
    EXPECT_TRUE(held.front().branch.empty());
    const std::string out = tmp() + "txnlog-crashed-sent.out";
    Base::FileInfo(out).deleteFile();
    recovered->writeSentFile(held.front().seq, out);
    {
        Base::FileInfo fi(out);
        Base::ifstream in(fi, std::ios::in | std::ios::binary);
        const std::string back((std::istreambuf_iterator<char>(in)),
                               std::istreambuf_iterator<char>());
        EXPECT_EQ(back, bytes);
    }
    Base::FileInfo(out).deleteFile();
    // And it can still be let go.
    EXPECT_TRUE(recovered->dropSentFile(held.front().seq));
    EXPECT_TRUE(recovered->sentFiles().empty());
    App::GetApplication().closeDocument(name.c_str());
}

TEST_F(TransactionLogTest, anObjectTheCopyBringsBackIsNotASecondOne)
{
    // Sec 30.37: the copy removes an object and undoes that. The undo's
    // row makes the object -- the one it was, under its id -- and an import
    // made a new one of it: for an object both had where they parted, and
    // for one of the copy's own that an earlier import had brought.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() {
        make("Obj")->Integer.setValue(1);
        make("Back")->Integer.setValue(2);
    });
    const long back = featureOf(doc(), "Back")->getID();
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-undo-ours.TStd";
    const std::string fork = tmp + "txnlog-undo-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));

    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs removed", [&]() { other->removeObject("Back"); });
    ASSERT_FALSE(other->getObject("Back"));
    ASSERT_TRUE(other->undo());
    ASSERT_TRUE(featureOf(other, "Back"));
    ASSERT_EQ(featureOf(other, "Back")->getID(), back);
    edit(other, "theirs changed", [&]() { featureOf(other, "Back")->Integer.setValue(5); });
    edit(other, "theirs made", [&]() {
        static_cast<App::FeatureTest*>(other->addObject("App::FeatureTest", "Theirs"))
            ->Integer.setValue(7);
    });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    edit(doc(), "ours", [&]() { featureOf(doc(), "Obj")->String.setValue("ours"); });
    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    EXPECT_TRUE(result.renamed.empty());
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_EQ(doc()->getObjects().size(), 3u);
    ASSERT_TRUE(featureOf(doc(), "Back"));
    EXPECT_EQ(featureOf(doc(), "Back")->getID(), back);
    EXPECT_EQ(featureOf(doc(), "Back")->Integer.getValue(), 5);
    ASSERT_TRUE(featureOf(doc(), "Theirs"));
    const long theirs = featureOf(doc(), "Theirs")->getID();

    // The copy's own object, which that import brought: removed, back.
    other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs removed again", [&]() { other->removeObject("Theirs"); });
    ASSERT_TRUE(other->undo());
    ASSERT_TRUE(featureOf(other, "Theirs"));
    edit(other, "theirs changed again", [&]() {
        featureOf(other, "Theirs")->Integer.setValue(8);
    });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());
    const auto again = doc()->importFork(fork);
    EXPECT_EQ(again.stoppedAt, 0) << again.reason;
    EXPECT_TRUE(again.extended);
    EXPECT_TRUE(again.renamed.empty());
    const auto more = doc()->mergeBranch(again.branch);
    EXPECT_TRUE(more.unresolved.empty());
    EXPECT_EQ(doc()->getObjects().size(), 3u);
    ASSERT_TRUE(featureOf(doc(), "Theirs"));
    EXPECT_EQ(featureOf(doc(), "Theirs")->getID(), theirs);
    EXPECT_EQ(featureOf(doc(), "Theirs")->Integer.getValue(), 8);
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aMergeOfThisFilesRowsStaysAMerge)
{
    // Sec 30.33, 30.34: the copy had work of its own when it took this
    // file's rows, so what it took is in a merge row of its own -- a row
    // that makes this file's objects. Brought back, the row makes them
    // under the ids and the names they have here, and is a merge still:
    // its second parent the row of this file it merged, which is then where
    // the merge of the branch starts from.
    App::DocumentParams::setTransactionLog(2);   // embedded
    doc()->setLastObjectId(6000);
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-back-ours.TStd";
    const std::string fork = tmp + "txnlog-back-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));

    edit(doc(), "ours made", [&]() { make("Mine")->Integer.setValue(10); });
    const long mine = featureOf(doc(), "Mine")->getID();
    log().flush();
    int64_t oursMade = 0;
    for (const auto& t : log().store().transactions()) {
        if (t.name == "ours made")
            oursMade = t.seq;
    }
    ASSERT_GT(oursMade, 0);
    ASSERT_TRUE(doc()->save());

    // The copy has a Mine of its own -- under the very id this file's has
    // -- so this file's comes there under another name, and another id.
    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs made", [&]() {
        auto made = static_cast<App::FeatureTest*>(other->addObject("App::FeatureTest", "Mine"));
        made->Integer.setValue(7);
    });
    ASSERT_EQ(featureOf(other, "Mine")->getID(), mine);
    const auto took = other->importFork(path);
    ASSERT_EQ(took.stoppedAt, 0) << took.reason;
    ASSERT_EQ(took.renamed.size(), 1u);
    const std::string there = took.renamed.begin()->second;
    ASSERT_NE(there, "Mine");
    const auto into = other->mergeBranch(took.branch);
    ASSERT_TRUE(into.unresolved.empty());
    ASSERT_TRUE(featureOf(other, there.c_str()));
    const long mineThere = featureOf(other, there.c_str())->getID();
    ASSERT_NE(mineThere, mine);
    edit(other, "theirs changed", [&]() {
        featureOf(other, there.c_str())->Integer.setValue(11);
        featureOf(other, "Obj")->Link.setValue(featureOf(other, there.c_str()));
    });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    EXPECT_EQ(result.rows, 3u);
    // The copy's own Mine is not this file's, and is renamed; this file's,
    // which the copy had renamed, is Mine again and no renaming to report.
    ASSERT_EQ(result.renamed.size(), 1u);
    EXPECT_EQ(result.renamed.begin()->first, "Mine");
    const std::string theirMine = result.renamed.begin()->second;
    EXPECT_NE(theirMine, "Mine");
    auto& store = log().store();
    App::LogBranch branch;
    ASSERT_TRUE(store.findBranch(result.branch, branch));
    int merges = 0;
    for (const auto& t : store.chain(branch.head, result.base + 1)) {
        const auto ops = store.ops(t.seq);
        if (ops.empty())
            continue;
        if (t.name == "theirs made" || t.name == "theirs changed") {
            EXPECT_EQ(t.kind, "user") << t.name;
            EXPECT_EQ(t.mergeFrom, 0) << t.name;
            continue;
        }
        ++merges;
        EXPECT_EQ(t.kind, "merge") << t.name;
        EXPECT_EQ(t.mergeFrom, oursMade) << t.name;
        int creates = 0;
        for (const auto& o : ops) {
            if (o.op != "create")
                continue;
            ++creates;
            EXPECT_EQ(o.cid, mine);
            EXPECT_EQ(o.cname, "Mine");
        }
        EXPECT_EQ(creates, 1);
    }
    EXPECT_EQ(merges, 1);

    // Nothing here has changed since the copy took it: nothing to ask.
    const auto preview = doc()->previewMerge(result.branch);
    EXPECT_EQ(preview.base, oursMade);
    EXPECT_EQ(preview.conflicts, 0u);
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_EQ(doc()->getObjects().size(), 3u);
    ASSERT_TRUE(featureOf(doc(), "Mine"));
    EXPECT_EQ(featureOf(doc(), "Mine")->getID(), mine);
    EXPECT_EQ(featureOf(doc(), "Mine")->Integer.getValue(), 11);
    ASSERT_TRUE(featureOf(doc(), theirMine.c_str()));
    EXPECT_EQ(featureOf(doc(), theirMine.c_str())->Integer.getValue(), 7);
    // The link the copy set names this file's object, by its name there.
    EXPECT_EQ(featureOf(doc(), "Obj")->Link.getValue(), featureOf(doc(), "Mine"));

    // A second round: this file changes the object the copy made, and the
    // copy takes that. Nothing comes a second time on that side either.
    edit(doc(), "ours again", [&]() {
        featureOf(doc(), theirMine.c_str())->Integer.setValue(8);
    });
    ASSERT_TRUE(doc()->save());
    other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    otherName = other->getName();
    other->setUndoMode(1);
    const size_t before = other->getObjects().size();
    const auto back = other->importFork(path);
    EXPECT_EQ(back.stoppedAt, 0) << back.reason;
    EXPECT_TRUE(back.renamed.empty());
    const auto round = other->mergeBranch(back.branch);
    EXPECT_TRUE(round.unresolved.empty());
    EXPECT_EQ(other->getObjects().size(), before);
    ASSERT_TRUE(featureOf(other, "Mine"));
    EXPECT_EQ(featureOf(other, "Mine")->getID(), mine);
    EXPECT_EQ(featureOf(other, "Mine")->Integer.getValue(), 8);
    ASSERT_TRUE(featureOf(other, there.c_str()));
    EXPECT_EQ(featureOf(other, there.c_str())->getID(), mineThere);
    EXPECT_EQ(featureOf(other, there.c_str())->Integer.getValue(), 11);
    EXPECT_EQ(featureOf(other, "Obj")->Link.getValue(), featureOf(other, there.c_str()));
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aMergeThatLeftSomethingOutIsARowLikeAny)
{
    // Sec 30.34: a replay may leave things out -- a view provider's ops
    // where there is no Gui. A merge row kept a merge says the branch holds
    // this file's rows up to the one it names, and what the copy left out
    // would read as taken back. Here the copy's replayed row is made to
    // lack one of the two changes of the row it stands for: its merge comes
    // as a row like any, and this file's change stays.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-left-ours.TStd";
    const std::string fork = tmp + "txnlog-left-theirs.TStd";
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(Base::FileInfo(path).copyTo(fork.c_str()));
    edit(doc(), "ours", [&]() {
        featureOf(doc(), "Obj")->String.setValue("ours");
        featureOf(doc(), "Obj")->Integer.setValue(5);
    });
    ASSERT_TRUE(doc()->save());

    App::Document* other = App::GetApplication().openDocument(fork.c_str());
    ASSERT_TRUE(other);
    const std::string otherName = other->getName();
    other->setUndoMode(1);
    edit(other, "theirs made", [&]() { other->addObject("App::FeatureTest", "Theirs"); });
    const auto took = other->importFork(path);
    ASSERT_EQ(took.stoppedAt, 0) << took.reason;
    ASSERT_EQ(took.rows, 1u);
    {
        auto otherLog = other->getTransactionLog();
        ASSERT_TRUE(otherLog);
        otherLog->flush();
        auto& theirs = otherLog->store();
        App::LogBranch came;
        ASSERT_TRUE(theirs.findBranch(took.branch, came));
        int rewritten = 0;
        for (const auto& t : theirs.chain(came.head, took.base + 1)) {
            if (t.name != "ours")
                continue;
            std::vector<App::LogOp> ops;
            for (const auto& o : theirs.ops(t.seq)) {
                if (o.prop != "String")
                    ops.push_back(o);
            }
            ASSERT_EQ(ops.size(), 1u);
            theirs.replaceTransactions(t, ops, {});
            ++rewritten;
        }
        ASSERT_EQ(rewritten, 1);
    }
    const auto into = other->mergeBranch(took.branch);
    ASSERT_TRUE(into.unresolved.empty());
    ASSERT_EQ(featureOf(other, "Obj")->Integer.getValue(), 5);
    ASSERT_STRNE(featureOf(other, "Obj")->String.getValue(), "ours");
    edit(other, "theirs changed", [&]() { featureOf(other, "Theirs")->Integer.setValue(3); });
    ASSERT_TRUE(other->save());
    App::GetApplication().closeDocument(otherName.c_str());
    App::GetApplication().setActiveDocument(doc());

    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    auto& store = log().store();
    App::LogBranch branch;
    ASSERT_TRUE(store.findBranch(result.branch, branch));
    for (const auto& t : store.chain(branch.head, result.base + 1)) {
        if (!store.ops(t.seq).empty()) {
            EXPECT_NE(t.kind, "merge") << t.name;
            EXPECT_EQ(t.mergeFrom, 0) << t.name;
        }
    }
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_STREQ(featureOf(doc(), "Obj")->String.getValue(), "ours");
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 5);
    ASSERT_TRUE(featureOf(doc(), "Theirs"));
    EXPECT_EQ(featureOf(doc(), "Theirs")->Integer.getValue(), 3);
    Base::FileInfo(path).deleteFile();
    Base::FileInfo(fork).deleteFile();
}

TEST_F(TransactionLogTest, aFileWithNoHistoryIsImportedAsOneRow)
{
    // Sec 30.19 (S.g): a copy handed out without the history says which
    // save it is (G1, G2); edited where there is no log and brought back,
    // it comes as one row -- the difference from the state at that save --
    // on a branch from that save's row.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() {
        make("Obj")->Integer.setValue(1);
        make("Gone");
    });
    const std::string tmp = this->tmp();
    const std::string path = tmp + "txnlog-state-ours.TStd";
    const std::string fork = tmp + "txnlog-state-theirs.TStd";
    const std::string strange = tmp + "txnlog-state-stranger.TStd";
    for (const auto& file : {path, fork, strange})
        Base::FileInfo(file).deleteFile();
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    edit(doc(), "ours", [&]() { featureOf(doc(), "Obj")->String.setValue("ours"); });
    log().flush();
    const int64_t atCopy = log().head();
    ASSERT_TRUE(doc()->saveCopy(fork.c_str(), false));

    // G1: the file's own save is known by its id, and G2: so is the copy's,
    // at the row the copy's state is -- which is not the file's save.
    auto& store = log().store();
    App::FileHistory::Saved own;
    App::FileHistory::Saved saved;
    ASSERT_TRUE(App::FileHistory::savedAs(path, own));
    ASSERT_TRUE(App::FileHistory::savedAs(fork, saved));
    EXPECT_TRUE(own.history);
    EXPECT_FALSE(saved.history);
    ASSERT_FALSE(own.saveId.empty());
    ASSERT_FALSE(saved.saveId.empty());
    EXPECT_NE(own.saveId, saved.saveId);
    int64_t version = 0;
    int64_t seq = 0;
    ASSERT_TRUE(App::TransactionLog::savedAt(store, own.saveId, version, seq));
    EXPECT_EQ(version, own.version);
    EXPECT_LT(seq, atCopy);
    ASSERT_TRUE(App::TransactionLog::savedAt(store, saved.saveId, version, seq));
    EXPECT_EQ(seq, atCopy);
    // The live document says what it said: the stamp was the copy's alone.
    auto mark = dynamic_cast<App::PropertyString*>(doc()->getPropertyByName("Version"));
    ASSERT_TRUE(mark);
    EXPECT_NE(std::string(mark->getValue()).find(own.saveId), std::string::npos);

    // This file goes on: an object under a name the copy will use too.
    edit(doc(), "ours later", [&]() { make("New")->Integer.setValue(100); });

    // The copy is edited where there is no log, and saved.
    auto elsewhere = [&](const std::function<void(App::Document*)>& change) {
        App::DocumentParams::setTransactionLog(0);
        App::Document* other = App::GetApplication().openDocument(fork.c_str());
        ASSERT_TRUE(other);
        EXPECT_FALSE(other->getTransactionLog());
        const std::string name = other->getName();
        change(other);
        ASSERT_TRUE(other->save());
        App::GetApplication().closeDocument(name.c_str());
        App::DocumentParams::setTransactionLog(2);
        App::GetApplication().setActiveDocument(doc());
    };
    elsewhere([&](App::Document* other) {
        featureOf(other, "Obj")->Integer.setValue(9);
        auto made = static_cast<App::FeatureTest*>(other->addObject("App::FeatureTest", "New"));
        made->Integer.setValue(7);
        featureOf(other, "Obj")->Link.setValue(made);
        other->removeObject("Gone");
        // What knows no log does not carry the log's own properties on.
        other->removeDynamicProperty("History");
        other->removeDynamicProperty("Branch");
    });

    // What it offers: itself, one thing to bring, from the copy's row.
    auto offered = doc()->forkBranches(fork);
    ASSERT_EQ(offered.size(), 1u);
    EXPECT_TRUE(offered[0].current);
    EXPECT_EQ(offered[0].base, atCopy);
    EXPECT_EQ(offered[0].ahead, 1u);

    log().flush();
    const int64_t headBefore = log().head();
    const size_t docsBefore = App::GetApplication().getDocuments().size();
    const auto result = doc()->importFork(fork);
    EXPECT_EQ(result.rows, 1u) << result.reason;
    EXPECT_EQ(result.stoppedAt, 0) << result.reason;
    EXPECT_EQ(result.base, atCopy);
    EXPECT_EQ(result.branch, "txnlog-state-theirs");
    EXPECT_FALSE(result.extended);
    EXPECT_EQ(log().head(), headBefore);
    EXPECT_EQ(App::GetApplication().getDocuments().size(), docsBefore);
    EXPECT_EQ(App::GetApplication().getActiveDocument(), doc());
    ASSERT_EQ(result.renamed.size(), 1u);
    const std::string theirNew = result.renamed.begin()->second;
    EXPECT_EQ(result.renamed.begin()->first, "New");
    EXPECT_NE(theirNew, "New");

    // One row on a branch from the copy's row, its author the file.
    App::LogBranch branch;
    ASSERT_TRUE(store.findBranch(result.branch, branch));
    EXPECT_EQ(branch.fromSeq, atCopy);
    std::map<int64_t, App::LogSession> sessions;
    for (const auto& s : store.sessions())
        sessions[s.id] = s;
    std::map<int64_t, App::LogUser> users;
    for (const auto& u : store.users())
        users[u.id] = u;
    int rows = 0;
    for (const auto& t : store.chain(branch.head, atCopy + 1)) {
        if (store.ops(t.seq).empty())
            continue;
        ++rows;
        const App::LogUser& author = users[sessions[t.session].user];
        EXPECT_EQ(author.kind, "fork");
        EXPECT_NE(author.name.find("(txnlog-state-theirs)"), std::string::npos) << author.name;
        std::set<std::string> ops;
        for (const auto& o : store.ops(t.seq)) {
            ops.insert(o.op);
            // Which file it is, and what it carries of a log, is not what
            // the document is: none of that is in the row.
            EXPECT_NE(o.ckind, "doc") << o.op << " " << o.prop;
        }
        EXPECT_TRUE(ops.count("create"));
        EXPECT_TRUE(ops.count("remove"));
        EXPECT_TRUE(ops.count("set"));
    }
    EXPECT_EQ(rows, 1);

    // The merge is any branch's: what both did, with nothing in conflict.
    const auto merged = doc()->mergeBranch(result.branch);
    EXPECT_GT(merged.seq, 0);
    EXPECT_TRUE(merged.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 9);
    EXPECT_STREQ(featureOf(doc(), "Obj")->String.getValue(), "ours");
    ASSERT_TRUE(featureOf(doc(), "New"));
    EXPECT_EQ(featureOf(doc(), "New")->Integer.getValue(), 100);
    ASSERT_TRUE(featureOf(doc(), theirNew.c_str()));
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->Integer.getValue(), 7);
    EXPECT_EQ(featureOf(doc(), "Obj")->Link.getValue(), featureOf(doc(), theirNew.c_str()));
    EXPECT_FALSE(doc()->getObject("Gone"));
    EXPECT_TRUE(doc()->getPropertyByName("History"));
    EXPECT_TRUE(doc()->getPropertyByName("Branch"));

    // G5: the same file again is nothing, and is offered as nothing.
    const auto none = doc()->importFork(fork);
    EXPECT_EQ(none.rows, 0u);
    EXPECT_EQ(none.seq, 0);
    offered = doc()->forkBranches(fork);
    ASSERT_EQ(offered.size(), 1u);
    EXPECT_EQ(offered[0].ahead, 0u);

    // Changed again: one more row on the same branch, the object that came
    // still the one it was.
    elsewhere([&](App::Document* other) { featureOf(other, "New")->Integer.setValue(8); });
    const auto again = doc()->importFork(fork);
    EXPECT_TRUE(again.extended);
    EXPECT_EQ(again.branch, result.branch);
    EXPECT_EQ(again.rows, 1u) << again.reason;
    EXPECT_TRUE(again.renamed.empty());
    const auto more = doc()->mergeBranch(result.branch);
    EXPECT_TRUE(more.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->Integer.getValue(), 8);
    EXPECT_EQ(featureOf(doc(), "New")->Integer.getValue(), 100);
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 9);

    // A branch asked of a file that has none is refused.
    EXPECT_THROW(doc()->importFork(fork, "main"), Base::Exception);

    // Sec 30.22: a file that names no save of this history is not refused.
    // This one is the file's kin all the same -- a copy that lost its
    // `Version` where there is no log -- with a value changed and an object
    // added. It comes as an independent branch, from nothing; an object
    // whose id and name are one of this file's is that object.
    ASSERT_TRUE(doc()->saveCopy(strange.c_str(), false));
    {
        App::DocumentParams::setTransactionLog(0);
        App::Document* other = App::GetApplication().openDocument(strange.c_str());
        ASSERT_TRUE(other);
        const std::string name = other->getName();
        other->removeDynamicProperty("Version");
        other->removeDynamicProperty("History");
        other->removeDynamicProperty("Branch");
        featureOf(other, "Obj")->Integer.setValue(50);
        other->addObject("App::FeatureTest", "Extra");
        ASSERT_TRUE(other->save());
        App::GetApplication().closeDocument(name.c_str());
        App::DocumentParams::setTransactionLog(2);
        App::GetApplication().setActiveDocument(doc());
    }
    App::FileHistory::Saved lost;
    ASSERT_TRUE(App::FileHistory::savedAs(strange, lost));
    EXPECT_TRUE(lost.saveId.empty());
    offered = doc()->forkBranches(strange);
    ASSERT_EQ(offered.size(), 1u);
    EXPECT_TRUE(offered[0].independent);
    EXPECT_EQ(offered[0].base, 0);
    EXPECT_EQ(offered[0].ahead, 1u);
    const auto kin = doc()->importFork(strange);
    EXPECT_TRUE(kin.independent);
    EXPECT_EQ(kin.base, 0);
    EXPECT_EQ(kin.rows, 1u) << kin.reason;
    EXPECT_EQ(kin.stoppedAt, 0) << kin.reason;
    EXPECT_TRUE(kin.renamed.empty());
    App::LogBranch apart;
    ASSERT_TRUE(store.findBranch(kin.branch, apart));
    EXPECT_EQ(apart.fromSeq, 0);
    {
        // The whole of it in one row that follows no row, the objects this
        // file knows under the ids it knows them by.
        const auto chain = store.chain(apart.head);
        ASSERT_FALSE(chain.empty());
        EXPECT_EQ(chain.front().parent, 0);
        std::map<std::string, long> made;
        for (const auto& t : chain) {
            for (const auto& o : store.ops(t.seq)) {
                if (o.op == "create")
                    made[o.cname] = o.cid;
            }
        }
        EXPECT_EQ(made["Obj"], featureOf(doc(), "Obj")->getID());
        EXPECT_EQ(made["New"], featureOf(doc(), "New")->getID());
        EXPECT_EQ(made[theirNew], featureOf(doc(), theirNew.c_str())->getID());
        ASSERT_TRUE(made.count("Extra"));
        EXPECT_FALSE(doc()->getObjectByID(made["Extra"]));
    }
    // Merged with no base: what is the same in both is the same, what
    // differs is for a side to be picked, what only the file has comes, and
    // nothing here is removed for the file not having it.
    // (Here both started from nothing, this document having been made new:
    // the base is no row, and what each holds is in its own rows. A
    // document opened from a file has no such rows; the Python case
    // testAFileThatSharesNoHistoryIsMergedByWhatItHolds is that one.)
    const auto preview = doc()->previewMerge(kin.branch);
    EXPECT_EQ(preview.base, 0);
    EXPECT_FALSE(preview.fastForward);
    EXPECT_EQ(preview.conflicts, 1u);
    std::map<std::string, std::string> kinds;
    for (const auto& c : preview.changes)
        kinds[c.key] = c.kind;
    EXPECT_EQ(kinds["Obj.Integer"], "conflict");
    EXPECT_EQ(kinds["Obj.String"], "same");
    EXPECT_EQ(kinds["Extra"], "take");
    const auto refused = doc()->mergeBranch(kin.branch);
    EXPECT_EQ(refused.seq, 0);
    EXPECT_EQ(refused.unresolved.size(), 1u);
    const size_t objects = doc()->getObjects().size();
    const auto joined = doc()->mergeBranch(kin.branch, {{"Obj.Integer", "theirs"}});
    EXPECT_GT(joined.seq, 0);
    EXPECT_TRUE(joined.unresolved.empty());
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 50);
    EXPECT_STREQ(featureOf(doc(), "Obj")->String.getValue(), "ours");
    EXPECT_TRUE(doc()->getObject("Extra"));
    EXPECT_EQ(doc()->getObjects().size(), objects + 1);
    EXPECT_EQ(featureOf(doc(), theirNew.c_str())->Integer.getValue(), 8);
    // The same file again is nothing; and once merged, nothing to merge.
    EXPECT_EQ(doc()->importFork(strange).rows, 0u);
    const auto after = doc()->previewMerge(kin.branch);
    EXPECT_TRUE(after.changes.empty());

    for (const auto& file : {path, fork, strange})
        Base::FileInfo(file).deleteFile();
}

// --- Audit of 2026-10-21 ---------------------------------------------------

TEST_F(TransactionLogTest, aRemovalWithNothingOpenIsLogged)
{
    // A removal in no transaction opened none before (upstream's rule:
    // only an object some undo step names gets a "Delete" step), so the
    // log had no `remove` op for it. With the log on it is an implicit
    // step like a write is.
    edit(doc(), "create", [&]() {
        make("Gone");
        make("Also");
    });
    for (int mode : {1, 0}) {
        doc()->setUndoMode(mode);
        const char* name = mode ? "Gone" : "Also";
        const size_t rows = log().store().transactions().size();
        doc()->removeObject(name);
        doc()->commitImplicitTransaction();
        const auto all = log().store().transactions();
        ASSERT_GT(all.size(), rows) << "undo mode " << mode;
        bool removed = false;
        for (const auto& o : log().store().ops(all.back().seq))
            removed = removed || (o.op == "remove" && o.cname == name);
        EXPECT_TRUE(removed) << "undo mode " << mode;
        EXPECT_FALSE(doc()->getObject(name));
    }
}

TEST_F(TransactionLogTest, undoDownToAnothersStepIsRefused)
{
    // Sec 30.10: another author's step is in no run of this one's. Undoing
    // down to it by id used to take every step of the actor's and return
    // false; it is refused before anything moves.
    edit(doc(), "create", [&]() { make("A"); });
    const App::Actor bob = actor(App::Actor::Invited, "bob", 42);
    int his = 0;
    {
        App::ActorScope scope(bob);
        doc()->openTransaction("his");
        featureOf(doc(), "A")->Integer.setValue(3);
        doc()->commitTransaction();
        his = doc()->getTransactionID(true);
    }
    edit(doc(), "mine", [&]() { featureOf(doc(), "A")->Float.setValue(2.5); });
    ASSERT_GT(his, 0);
    EXPECT_FALSE(doc()->undo(his));
    EXPECT_EQ(undosOf(doc(), nullptr), (Names {"mine", "create"}));
    EXPECT_EQ(undosOf(doc(), &bob), (Names {"his"}));
    EXPECT_EQ(featureOf(doc(), "A")->Integer.getValue(), 3);
    EXPECT_DOUBLE_EQ(featureOf(doc(), "A")->Float.getValue(), 2.5);
}

TEST_F(TransactionLogTest, aRecreatedObjectKeepsItsPythonExtensions)
{
    // Sec 9.2: an object made again by type -- a cold undo, a restore, a
    // branch switch -- gets the Python extensions it had, which the create
    // and remove ops carry; a group extension's Group among them.
    edit(doc(), "create", [&]() {
        auto obj = doc()->addObject("App::FeaturePython", "Grp");
        Base::Type type = Base::Type::fromName("App::GroupExtensionPython");
        ASSERT_FALSE(type.isBad());
        auto ext = static_cast<App::Extension*>(type.createInstance());
        ASSERT_TRUE(ext);
        ext->initExtension(obj);
        ASSERT_TRUE(obj->hasExtension(App::GroupExtension::getExtensionClassTypeId()));
    });
    const int64_t version = doc()->snapshotToLog();
    ASSERT_GT(version, 0);
    edit(doc(), "remove", [&]() { doc()->removeObject("Grp"); });
    ASSERT_FALSE(doc()->getObject("Grp"));

    ASSERT_TRUE(doc()->restoreVersion(version));
    auto back = doc()->getObject("Grp");
    ASSERT_TRUE(back);
    EXPECT_TRUE(back->hasExtension(App::GroupExtension::getExtensionClassTypeId()));
    EXPECT_TRUE(back->getPropertyByName("Group"));

    // And through a cold undo of the removal row itself.
    ASSERT_TRUE(doc()->undo());   // the restore
    ASSERT_FALSE(doc()->getObject("Grp"));
    const int64_t removal = rowNamed(log(), "remove");
    ASSERT_GT(removal, 0);
    edit(doc(), "since", [&]() { make("Other"); });
    ASSERT_TRUE(doc()->undoLogged(removal)) << doc()->undoRefusal();
    back = doc()->getObject("Grp");
    ASSERT_TRUE(back);
    EXPECT_TRUE(back->hasExtension(App::GroupExtension::getExtensionClassTypeId()));
}

TEST_F(TransactionLogTest, aCopyBroughtUpToDateHoldsWhatACopyMadeWholeDoes)
{
    // docs/TransactionLogJournal.md sec 38.9: a folder's copy of the store, copied
    // at one save, is brought up to date at the next by what changed since.
    // It then holds the rows a copy made whole then holds. A row the copy no
    // longer has -- retention took it out -- is left out of the changes to
    // it, not refused.
    const std::string live = Base::FileInfo::getTempFileName("txnlog-live") + ".db";
    const std::string kept = Base::FileInfo::getTempFileName("txnlog-kept") + ".db";
    const std::string whole = Base::FileInfo::getTempFileName("txnlog-whole") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(live);
        auto row = [&store](const char* name, int64_t parent) {
            App::LogTransaction t;
            t.parent = parent;
            t.branch = 1;
            t.kind = "user";
            t.name = name;
            std::vector<App::LogOp> ops(1);
            ops[0].op = "set";
            ops[0].ckind = "obj";
            ops[0].cid = 1;
            ops[0].prop = "Length";
            return store->append(t, ops);
        };
        const int64_t one = row("one", 0);
        const int64_t two = row("two", one);
        store->setMeta("save_id", "first");
        store->copyTo(kept);
        if (!store->beginChanges())
            GTEST_SKIP() << "this build's SQLite records no changes";

        const int64_t three = row("three", two);
        store->setMeta("save_id", "second");
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = three;
        store->addBranch(side);
        store->removeTransactions({one});
        std::string changes;
        ASSERT_TRUE(store->takeChanges(changes));
        EXPECT_FALSE(changes.empty());
        store->copyTo(whole);

        auto copy = App::TransactionStore::openSQLiteCopy(kept);
        copy->applyChanges(changes);
        EXPECT_EQ(copy->getMeta("save_id"), "second");
        EXPECT_EQ(copy->differences(whole), std::vector<std::string>());

        // Recorded again from the take: only what follows it.
        row("four", three);
        ASSERT_TRUE(store->takeChanges(changes));
        // The copy lost row two meanwhile, as a trim of it would.
        copy->removeTransactions({two});
        copy->applyChanges(changes);
        std::vector<std::string> names;
        for (const auto& t : copy->transactions(0, 100))
            names.push_back(t.name);
        EXPECT_EQ(names, std::vector<std::string>({"three", "four"}));
    }
    // The copy carries no WAL beside it.
    EXPECT_FALSE(Base::FileInfo(kept + "-wal").exists());
    for (const auto& p : {live, kept, whole}) {
        Base::FileInfo(p).deleteFile();
        Base::FileInfo(p + "-wal").deleteFile();
        Base::FileInfo(p + "-shm").deleteFile();
    }
}

/// The guard of destroyedObjectsLeaveNothingHeld: values stay right when
/// the log forgets. An object whose removal is undone comes back with its
/// own properties -- the same ids -- which the log holds again, and a
/// snapshot composed after it (verify on) carries its values and restores
/// them; another object, destroyed when its removal's step is dropped,
/// takes nothing of the first's with it.
TEST_F(TransactionLogTest, anUndoneRemovalComesBackWithItsValues)
{
    doc()->SplitXML.setValue(false);
    doc()->openTransaction("create");
    auto obj = make("Obj");
    obj->Integer.setValue(21);
    obj->String.setValue("kept");
    make("Gone")->Integer.setValue(5);
    doc()->commitTransaction();
    ASSERT_GT(doc()->snapshotToLog(), 0);
    std::vector<App::Property*> props;
    obj->getPropertyList(props);
    auto heldOfObj = [&]() {
        size_t n = 0;
        for (auto prop : props)
            n += log().recorded(*prop);
        return n;
    };
    const size_t heldBefore = heldOfObj();
    ASSERT_GT(heldBefore, 0u);

    doc()->openTransaction("remove Gone");
    doc()->removeObject("Gone");
    doc()->commitTransaction();
    doc()->openTransaction("remove Obj");
    doc()->removeObject("Obj");
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());
    ASSERT_EQ(doc()->getObject("Obj"), obj);
    // Gone's removal is not undoable from here: it is destroyed
    doc()->clearUndos();
    EXPECT_FALSE(doc()->getObject("Gone"));
    // What the log held of Obj it holds again, to be claimed by the next
    // snapshot rather than written again
    EXPECT_EQ(heldOfObj(), heldBefore) << "of Obj's " << props.size() << " properties";

    const bool verify = App::DocumentParams::getTransactionLogVerify();
    App::DocumentParams::setTransactionLogVerify(true);
    const int64_t v = doc()->snapshotToLog();
    App::DocumentParams::setTransactionLogVerify(verify);
    ASSERT_GT(v, 0);
    auto manifest = log().store().manifest(v);
    ASSERT_FALSE(manifest.empty());
    App::CapturedValue composed;
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_NE(composed.fragment.find("<Integer value=\"21\"/>"), std::string::npos);
    EXPECT_NE(composed.fragment.find("kept"), std::string::npos);
    EXPECT_EQ(composed.fragment.find("Gone"), std::string::npos);

    doc()->openTransaction("edit");
    obj->Integer.setValue(22);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->restoreVersion(v));
    auto restored = static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    ASSERT_TRUE(restored);
    EXPECT_EQ(restored->Integer.getValue(), 21);
    EXPECT_STREQ(restored->String.getValue(), "kept");
    EXPECT_FALSE(doc()->getObject("Gone"));
}

/// A property id is never taken again, so what the log holds of a property
/// is dead weight once its object is destroyed. It was kept for the life of
/// the file's log: the worker's hash by id and the document's set of ids it
/// holds grew by an object's properties with every object ever destroyed.
/// The ways an object is destroyed for good, 200 times over: its removal's
/// step dropped (here by clearUndos; the undo limit drops them the same
/// way) and its removal with undo off -- each held 44 ids an object more
/// before -- and its creation aborted, which reaches no row and so holds
/// nothing either way. Neither count may grow past what it was after the
/// first rounds.
TEST_F(TransactionLogTest, destroyedObjectsLeaveNothingHeld)
{
    doc()->openTransaction("create");
    make("Kept")->Integer.setValue(1);
    doc()->commitTransaction();

    auto round = [&](int i) {
        doc()->openTransaction("create");
        auto o = make("Removed");
        o->Integer.setValue(i);
        o->String.setValue("removed");
        doc()->commitTransaction();
        doc()->openTransaction("remove");
        doc()->removeObject(o->getNameInDocument());
        doc()->commitTransaction();

        doc()->openTransaction("aborted");
        make("Aborted")->Integer.setValue(i);
        doc()->abortTransaction();

        doc()->setUndoMode(0);
        auto u = make("Unrecorded");
        u->Integer.setValue(i);
        doc()->recompute();
        doc()->removeObject(u->getNameInDocument());
        doc()->setUndoMode(1);
    };
    for (int i = 0; i < 10; ++i)
        round(i);
    doc()->clearUndos();
    ASSERT_GT(doc()->snapshotToLog(), 0);
    const size_t held = log().heldCount();
    const size_t recorded = log().recordedCount();

    for (int i = 10; i < 210; ++i) {
        round(i);
        if (i % 20 == 0)
            doc()->clearUndos();
    }
    doc()->clearUndos();
    ASSERT_GT(doc()->snapshotToLog(), 0);
    EXPECT_LE(log().heldCount(), held) << "after the first 10 rounds: " << held;
    EXPECT_LE(log().recordedCount(), recorded) << "after the first 10 rounds: " << recorded;
    EXPECT_EQ(doc()->getObjects().size(), 1u);
}

/// A dynamic property removed is destroyed -- an undo makes a new one, of
/// another id -- so what the log holds of it is dead weight from the
/// removal on. It was kept for the life of the file's log, and the row a
/// commit writes of the removal put it back (the before value, held under
/// the dead id). 100 rounds of a property added, set and removed in steps
/// the undo stack keeps, then 100 of one added and set in a step and
/// removed with undo off: neither count may grow past what it was after the
/// first rounds.
TEST_F(TransactionLogTest, removedDynamicPropertiesLeaveNothingHeld)
{
    doc()->openTransaction("create");
    auto host = make("Host");
    doc()->commitTransaction();

    auto kept = [&](int i) {
        doc()->openTransaction("add");
        auto prop = host->addDynamicProperty("App::PropertyInteger", "Dyn");
        ASSERT_TRUE(prop);
        static_cast<App::PropertyInteger*>(prop)->setValue(i);
        doc()->commitTransaction();
        doc()->openTransaction("remove");
        ASSERT_TRUE(host->removeDynamicProperty("Dyn"));
        doc()->commitTransaction();
    };
    auto unrecorded = [&](int i) {
        doc()->openTransaction("add");
        auto prop = host->addDynamicProperty("App::PropertyInteger", "Off");
        ASSERT_TRUE(prop);
        static_cast<App::PropertyInteger*>(prop)->setValue(i);
        doc()->commitTransaction();
        doc()->setUndoMode(0);
        ASSERT_TRUE(host->removeDynamicProperty("Off"));
        doc()->setUndoMode(1);
    };
    for (int i = 0; i < 10; ++i) {
        kept(i);
        unrecorded(i);
    }
    ASSERT_GT(doc()->snapshotToLog(), 0);
    const size_t held = log().heldCount();
    const size_t recorded = log().recordedCount();

    for (int i = 10; i < 110; ++i)
        kept(i);
    ASSERT_GT(doc()->snapshotToLog(), 0);
    EXPECT_LE(log().heldCount(), held) << "undo on; after the first rounds: " << held;
    EXPECT_LE(log().recordedCount(), recorded) << "undo on; after the first rounds: " << recorded;

    for (int i = 110; i < 210; ++i)
        unrecorded(i);
    ASSERT_GT(doc()->snapshotToLog(), 0);
    EXPECT_LE(log().heldCount(), held) << "undo off; after the first rounds: " << held;
    EXPECT_LE(log().recordedCount(), recorded) << "undo off; after the first rounds: " << recorded;
}

/// The guard of removedDynamicPropertiesLeaveNothingHeld: a dynamic
/// property whose removal is undone comes back -- a new property of the
/// same name -- with its value, which the next composed snapshot (verify
/// on) carries and restores.
TEST_F(TransactionLogTest, anUndoneDynamicPropertyRemovalComesBackWithItsValue)
{
    doc()->SplitXML.setValue(false);
    doc()->openTransaction("create");
    auto host = make("Host");
    auto prop = host->addDynamicProperty("App::PropertyInteger", "Dyn");
    ASSERT_TRUE(prop);
    static_cast<App::PropertyInteger*>(prop)->setValue(4242);
    doc()->commitTransaction();
    ASSERT_GT(doc()->snapshotToLog(), 0);

    doc()->openTransaction("remove");
    ASSERT_TRUE(host->removeDynamicProperty("Dyn"));
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->undo());
    auto back = dynamic_cast<App::PropertyInteger*>(host->getDynamicPropertyByName("Dyn"));
    ASSERT_TRUE(back);
    EXPECT_EQ(back->getValue(), 4242);

    const bool verify = App::DocumentParams::getTransactionLogVerify();
    App::DocumentParams::setTransactionLogVerify(true);
    const int64_t v = doc()->snapshotToLog();
    App::DocumentParams::setTransactionLogVerify(verify);
    ASSERT_GT(v, 0);
    auto manifest = log().store().manifest(v);
    ASSERT_FALSE(manifest.empty());
    App::CapturedValue composed;
    ASSERT_TRUE(log().readValue(manifest[0].hash, composed));
    EXPECT_NE(composed.fragment.find("4242"), std::string::npos);

    doc()->openTransaction("edit");
    back->setValue(1);
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->restoreVersion(v));
    auto restored = static_cast<App::FeatureTest*>(doc()->getObject("Host"));
    ASSERT_TRUE(restored);
    auto again = dynamic_cast<App::PropertyInteger*>(restored->getDynamicPropertyByName("Dyn"));
    ASSERT_TRUE(again);
    EXPECT_EQ(again->getValue(), 4242);
}

#ifdef _WIN32
# include <windows.h>

// One folder by its 8.3 short name and by its long one is one file to
// FileHistory::samePath, and one text to canonicalPath since register 1094: a
// folder save under a TEMP spelled with a short name (a user folder of more than
// eight letters) never kept a file before (the writer hands the long form,
// FileName keeps the short).
TEST(FileHistorySamePath, aShortNameAndItsLongOneAreOneFile)
{
    namespace fs = std::filesystem;
    // The test's temp may be on a volume that makes no 8.3 names: the
    // user's own temp (on the system drive) is the other try.
    std::vector<fs::path> bases {fs::temp_directory_path()};
    if (const char* local = std::getenv("LOCALAPPDATA"))
        bases.push_back(fs::path(local) / "Temp");
    fs::path dir;
    std::wstring longW;
    std::wstring shortW;
    for (const auto& base : bases) {
        std::error_code ec;
        const fs::path candidate = base / "fcad samepath long folder name";
        fs::create_directories(candidate, ec);
        if (ec)
            continue;
        std::wstring s(MAX_PATH, L'\0');
        const DWORD n = GetShortPathNameW(candidate.wstring().c_str(), s.data(), MAX_PATH);
        if (n > 0 && n < MAX_PATH) {
            s.resize(n);
            if (_wcsicmp(s.c_str(), candidate.wstring().c_str()) != 0) {
                dir = candidate;
                longW = candidate.wstring();
                shortW = s;
                break;
            }
        }
        fs::remove_all(candidate, ec);
    }
    if (dir.empty())
        GTEST_SKIP() << "no 8.3 name on these volumes";
    const std::string longPath = fs::path(longW).string();
    const std::string shortPath = fs::path(shortW).string();
    EXPECT_EQ(App::FileHistory::canonicalPath(longPath),
              App::FileHistory::canonicalPath(shortPath));
    EXPECT_TRUE(App::FileHistory::samePath(longPath, shortPath));
    EXPECT_TRUE(App::FileHistory::samePath(shortPath, longPath));
    // a file not there yet, under either spelling of its folder
    EXPECT_TRUE(App::FileHistory::samePath(longPath + "\\New.TStd", shortPath + "/New.TStd"));
    EXPECT_FALSE(App::FileHistory::samePath(longPath + "\\New.TStd", shortPath + "\\Other.TStd"));
    EXPECT_FALSE(App::FileHistory::samePath(longPath, fs::temp_directory_path().string()));
    fs::remove_all(dir);
}

// A file is told by any case of its name, but in a folder that has "a" and "A"
// as two files (register 1094)
TEST(FileHistorySamePath, aFolderThatTellsCasesApartHasTwoFiles)
{
    namespace fs = std::filesystem;
    const fs::path top = fs::temp_directory_path() / "fcad samepath cases";
    std::error_code ec;
    fs::remove_all(top, ec);
    fs::create_directories(top / "any");
    fs::create_directories(top / "apart");
    const auto same = [](const fs::path& a, const fs::path& b) {
        return App::FileHistory::samePath(a.string(), b.string())
            && App::FileHistory::pathKey(a.string()) == App::FileHistory::pathKey(b.string());
    };
    const auto write = [](const fs::path& file) {
        std::ofstream(file) << file.filename().string();
    };
    write(top / "any" / "Doc.TStd");
    EXPECT_TRUE(same(top / "any" / "Doc.TStd", top / "any" / "DOC.tstd"));
    // not there yet
    EXPECT_TRUE(same(top / "any" / "New.TStd", top / "ANY" / "new.tstd"));

    // FileCaseSensitiveInfo, not in every SDK
    ULONG flags = 1;
    HANDLE folder = CreateFileW((top / "apart").wstring().c_str(), FILE_WRITE_ATTRIBUTES,
                                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    ASSERT_NE(folder, INVALID_HANDLE_VALUE);
    const bool set = SetFileInformationByHandle(folder, static_cast<FILE_INFO_BY_HANDLE_CLASS>(23),
                                                &flags, sizeof(flags));
    CloseHandle(folder);
    if (!set) {
        fs::remove_all(top, ec);
        GTEST_SKIP() << "this system sets no folder to tell cases apart";
    }
    write(top / "apart" / "Doc.TStd");
    write(top / "apart" / "doc.TStd");
    EXPECT_FALSE(same(top / "apart" / "Doc.TStd", top / "apart" / "doc.TStd"));
    EXPECT_TRUE(same(top / "apart" / "Doc.TStd", top / "APART" / "Doc.TStd"));
    fs::remove_all(top, ec);
}
#endif

namespace App
{
/// Register 412: a Restore() that writes ANOTHER property of its owner -- the
/// owner's Float, set to the restored value and a half
class TestRestoreSetsSibling: public App::PropertyInteger
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    void Restore(Base::XMLReader& reader) override
    {
        App::PropertyInteger::Restore(reader);
        if (auto owner = dynamic_cast<App::FeatureTest*>(getContainer())) {
            owner->Float.setValue(getValue() + 0.5);
        }
    }
    App::Property* Copy() const override
    {
        auto p = new TestRestoreSetsSibling();
        p->setValue(getValue());
        return p;
    }
};
}  // namespace App

TYPESYSTEM_SOURCE(App::TestRestoreSetsSibling, App::PropertyInteger)

// Register 412: a value restored from a log fragment -- a worker's put-in, a
// restore to a version -- is told to its owner once, before and after, as
// any write is. restoreValue() brackets the restore with aboutToSetValue()
// and hasSetValue() for the Restore()s that write their member and say
// nothing (an expression engine's); most Restore()s call setValue() and say
// it themselves, and each was told twice. The bracket's two claims stay:
// the transaction takes the value from before the restore, as one step.
TEST_F(TransactionLogTest, aValueRestoredFromAFragmentIsToldOnce)
{
    auto a = make("A");
    a->Integer.setValue(3);
    const App::CapturedValue three = App::captureValue(*doc(), a->Integer);
    ASSERT_TRUE(three.ok);
    a->Integer.setValue(5);

    int before = 0;
    int after = 0;
    const App::Property* counted = nullptr;
    auto c1 = doc()->signalBeforeChangeObject.connect(
        [&](const App::DocumentObject&, const App::Property& p) {
            before += (&p == counted);
        });
    auto c2 = doc()->signalChangedObject.connect(
        [&](const App::DocumentObject&, const App::Property& p) {
            after += (&p == counted);
        });

    // A Restore() that calls setValue() itself
    counted = &a->Integer;
    doc()->setUndoMode(1);
    doc()->openTransaction("restore");
    App::restoreValue(a->Integer, three);
    doc()->commitTransaction();
    EXPECT_EQ(a->Integer.getValue(), 3);
    EXPECT_EQ(before, 1);
    EXPECT_EQ(after, 1);
    // ... the transaction took the value from before it, as one step
    EXPECT_EQ(doc()->getAvailableUndoNames(), std::vector<std::string> {"restore"});
    EXPECT_TRUE(doc()->undo());
    EXPECT_EQ(a->Integer.getValue(), 5);

    // A Restore() that writes its member and says nothing: the bracket's
    a->setExpression(App::ObjectIdentifier::parse(a, "Float"),
                     std::shared_ptr<App::Expression>(App::Expression::parse(a, "1 + 1")));
    const App::CapturedValue engine = App::captureValue(*doc(), a->ExpressionEngine);
    ASSERT_TRUE(engine.ok);
    counted = &a->ExpressionEngine;
    before = after = 0;
    App::restoreValue(a->ExpressionEngine, engine);
    EXPECT_EQ(before, 1);
    EXPECT_EQ(after, 1);
}

// Register 412: the mark is the restored property's own -- another property
// its Restore() writes is told as ever, once
TEST_F(TransactionLogTest, aRestoreThatWritesAnotherPropertyTellsBothOnce)
{
    static bool registered = false;
    if (!registered) {
        App::TestRestoreSetsSibling::init();
        registered = true;
    }
    auto a = make("A");
    auto twin = a->addDynamicProperty("App::TestRestoreSetsSibling", "Twin");
    ASSERT_TRUE(twin);
    static_cast<App::PropertyInteger*>(twin)->setValue(7);
    const App::CapturedValue seven = App::captureValue(*doc(), *twin);
    ASSERT_TRUE(seven.ok);
    static_cast<App::PropertyInteger*>(twin)->setValue(1);

    int toldTwin = 0;
    int toldFloat = 0;
    auto c = doc()->signalChangedObject.connect(
        [&](const App::DocumentObject&, const App::Property& p) {
            toldTwin += (&p == twin);
            toldFloat += (&p == &a->Float);
        });
    App::restoreValue(*twin, seven);
    EXPECT_EQ(static_cast<App::PropertyInteger*>(twin)->getValue(), 7);
    EXPECT_DOUBLE_EQ(a->Float.getValue(), 7.5);
    EXPECT_EQ(toldTwin, 1);
    EXPECT_EQ(toldFloat, 1);
}

// Registers 342 and 344: `version`'s `cause` and `comment`, added with no new
// layout number. A store without them -- a build's before them -- is read
// as it is where it is not written: '' for both, no ALTER, nothing said,
// however often it is opened; opened to be written, it gets them, and its
// rows read the defaults.
TEST_F(TransactionLogTest, versionColumnsComeWithAWriteAndAreReadQuietlyWithout)
{
    const std::string path = Base::FileInfo::getTempFileName("txnlog-vercols") + ".db";
    const char* count = "SELECT count(*) FROM pragma_table_info('version')"
                        " WHERE name IN ('cause','comment')";
    int64_t num = 0;
    {
        auto store = App::TransactionStore::openSQLite(path);
        App::LogVersion v;
        v.uuid = "vercols";
        v.cause = "auto";
        v.comment = "kept";
        num = store->addVersion(v, {});
        const auto vs = store->versions();
        ASSERT_EQ(vs.size(), 1U);
        EXPECT_EQ(vs[0].cause, "auto");
        EXPECT_EQ(vs[0].comment, "kept");
        EXPECT_TRUE(store->commentVersion(num, "again"));
        App::LogVersion back;
        ASSERT_TRUE(store->getVersion(num, back));
        EXPECT_EQ(back.comment, "again");
        EXPECT_EQ(back.kind, "unnamed");
    }
    EXPECT_EQ(rawInt(path, count), 2);
    // A store of a build before them: the same layout number, no columns
    rawSql(path, "ALTER TABLE version DROP COLUMN cause; ALTER TABLE version DROP COLUMN comment;");
    ASSERT_EQ(rawInt(path, count), 0);
    {
        WarningsHeard heard;
        for (int i = 0; i < 3; ++i) {
            auto store = App::TransactionStore::openSQLite(path, true);
            const auto vs = store->versions();
            ASSERT_EQ(vs.size(), 1U);
            EXPECT_EQ(vs[0].cause, "");
            EXPECT_EQ(vs[0].comment, "");
            App::LogVersion one;
            EXPECT_TRUE(store->getVersion(num, one));
            EXPECT_FALSE(store->commentVersion(num, "not here"));
            auto reader = App::TransactionStore::openSQLiteReader(path);
            EXPECT_EQ(reader->versions().size(), 1U);
        }
        EXPECT_TRUE(heard.said.empty()) << heard.said.front();
    }
    EXPECT_EQ(rawInt(path, count), 0);
    {
        auto store = App::TransactionStore::openSQLite(path);
        const auto vs = store->versions();
        ASSERT_EQ(vs.size(), 1U);
        EXPECT_EQ(vs[0].comment, "");
        EXPECT_TRUE(store->commentVersion(num, "later"));
    }
    EXPECT_EQ(rawInt(path, count), 2);
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, rowHeadsAndRangesAgreeWithTheFullRows)
{
    // Register 343: the transaction panel keeps a skeleton of every row and
    // reads the texts of the rows it shows. Each lighter query is the full
    // rows' answer, cut down: the same rows, the same fields.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-heads") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        auto row = [&](int64_t parent, int64_t branch, const char* kind, const char* script,
                       bool withOp) {
            App::LogTransaction t;
            t.parent = parent;
            t.branch = branch;
            t.kind = kind;
            t.name = std::string("row ") + kind;
            t.origin = "python";
            t.script = script;
            std::vector<App::LogOp> ops;
            if (withOp) {
                ops.resize(1);
                ops[0].op = "set";
                ops[0].ckind = "obj";
                ops[0].cid = 7;
                ops[0].prop = "A";
                ops[0].vafter = kind;
            }
            return store->append(t, ops);
        };
        const int64_t a1 = row(0, 1, "user", "App.a = 1", true);
        const int64_t r2 = row(a1, 1, "recompute", "{\"record\":1}", false);   // a record
        const int64_t a3 = row(r2, 1, "user", "", true);
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = a3;
        side.head = a3;
        side.idBase = 100000;
        const int64_t sideId = store->addBranch(side);
        const int64_t s4 = row(a3, sideId, "user", "App.b = 2", true);
        const int64_t l5 = row(a3, 1, "login", "", false);                   // a login
        const int64_t m6 = row(l5, 1, "user", std::string(5000, 'x').c_str(), true);

        const auto full = store->transactions();
        const auto heads = store->rowHeads();
        ASSERT_EQ(heads.size(), full.size());
        std::set<int64_t> changing;
        for (int64_t seq : store->rowsWithOps(0))
            changing.insert(seq);
        for (size_t i = 0; i < full.size(); ++i) {
            EXPECT_EQ(heads[i].seq, full[i].seq);
            EXPECT_EQ(heads[i].parent, full[i].parent);
            EXPECT_EQ(heads[i].mergeFrom, full[i].mergeFrom);
            EXPECT_EQ(heads[i].branch, full[i].branch);
            EXPECT_EQ(heads[i].session, full[i].session);
            EXPECT_EQ(heads[i].record, changing.count(full[i].seq) == 0) << full[i].seq;
            EXPECT_EQ(heads[i].login, full[i].kind == "login") << full[i].seq;
        }
        EXPECT_TRUE(heads[1].record);
        EXPECT_TRUE(heads[4].login);
        EXPECT_EQ(store->rowHeads(s4).size(), 3U);

        // a range, with and without the scripts
        const auto bare = store->transactionsBetween(r2, l5, false);
        const auto withScripts = store->transactionsBetween(r2, l5, true);
        ASSERT_EQ(bare.size(), 4U);
        ASSERT_EQ(withScripts.size(), 4U);
        for (size_t i = 0; i < bare.size(); ++i) {
            const auto& f = full[i + 1];
            EXPECT_EQ(bare[i].seq, f.seq);
            EXPECT_EQ(bare[i].name, f.name);
            EXPECT_EQ(bare[i].kind, f.kind);
            EXPECT_EQ(bare[i].origin, f.origin);
            EXPECT_EQ(bare[i].time, f.time);
            EXPECT_EQ(bare[i].session, f.session);
            EXPECT_EQ(bare[i].inverts, f.inverts);
            EXPECT_TRUE(bare[i].script.empty());
            EXPECT_EQ(withScripts[i].script, f.script);
        }
        EXPECT_TRUE(store->transactionsBetween(m6 + 1, m6 + 10, false).empty());

        // a branch's chain, as seqs
        auto seqs = [](const std::vector<App::LogTransaction>& rows) {
            std::vector<int64_t> out;
            for (const auto& t : rows)
                out.push_back(t.seq);
            return out;
        };
        EXPECT_EQ(store->chainSeqs(m6), seqs(store->chain(m6)));
        EXPECT_EQ(store->chainSeqs(s4), seqs(store->chain(s4)));
        EXPECT_EQ(store->chainSeqs(s4, r2 + 1), seqs(store->chain(s4, r2 + 1)));

        // one row's script, the long one too
        EXPECT_EQ(store->script(m6), std::string(5000, 'x'));
        EXPECT_EQ(store->script(a1), "App.a = 1");
        EXPECT_EQ(store->script(a3), "");
        EXPECT_EQ(store->script(m6 + 100), "");
    }
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, objectSetsAreTheRowsOpsTheDiffKeeps)
{
    // Register 1019: the transaction panel compares what a row made of its
    // objects' values -- the sets of an object's property with a value
    // after. It read every op of the row and kept those; the store now
    // hands out those alone. For every kind of row the answer is what was
    // kept before: the same ops, whole, in idx order.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-objsets") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        // a value as the log names one, 40 hex digits (stored as 20 bytes),
        // and one that is no hash (stored as text)
        auto ref = [](int n) {
            std::string hex(40, '0');
            const std::string digits = std::to_string(n);
            hex.replace(hex.size() - digits.size(), digits.size(), digits);
            return hex;
        };
        std::vector<App::LogOp> ops;
        auto op = [&](const char* what, const char* ckind, long cid, const char* prop,
                      const std::string& before, const std::string& after) {
            App::LogOp o;
            o.op = what;
            o.ckind = ckind;
            o.cid = cid;
            o.prop = prop;
            o.ptype = "App::PropertyFloat";
            o.vbefore = before;
            o.vafter = after;
            if (o.op == "create" || o.op == "remove") {
                o.cname = "Box";
                o.ctype = "Part::Box";
            }
            ops.push_back(o);
            return &ops.back();
        };
        auto append = [&](const char* kind, const char* name) {
            App::LogTransaction t;
            t.kind = kind;
            t.name = name;
            const int64_t seq = store->append(t, ops);
            ops.clear();
            return seq;
        };
        std::vector<int64_t> rows;
        // many sets, one property set twice, one recomputed, one that
        // followed a shape, one with its touched state
        for (int k = 0; k < 40; ++k)
            op("set", "obj", 100 + k, "Placement", ref(k), ref(1000 + k));
        op("set", "obj", 100, "Placement", ref(1000), ref(2000));
        op("set", "obj", 100, "Shape", ref(1), ref(2))->derived = true;
        op("set", "obj", 101, "Support", ref(3), ref(4))->followed = true;
        op("set", "obj", 102, "Length", "10", "12")->touched = 3;
        rows.push_back(append("user", "many sets"));
        // mixed: made, deleted, a property added and taken away, the view's
        // and the document's own, a set whose value after is not there yet
        op("create", "obj", 9, "", "", "");
        op("create", "view", 9, "", "", "");
        op("set", "obj", 9, "Width", "", ref(5));
        op("set", "view", 9, "LineWidth", "", ref(6));
        op("set", "obj", 5, "Label", ref(7), "");
        op("set", "view", 5, "ShapeColor", ref(8), "");
        op("remove", "view", 5, "", "", "");
        op("remove", "obj", 5, "", "", "");
        op("addprop", "obj", 7, "Own", "", "");
        op("set", "obj", 7, "Own", "", ref(9));
        op("delprop", "obj", 7, "Old", ref(10), "");
        op("set", "doc", 0, "Comment", ref(11), ref(12));
        op("set", "obj", 7, "Height", ref(13), "");
        op("set", "obj", 7, "Length", ref(14), ref(15));
        rows.push_back(append("user", "mixed"));
        // a delete: what each object was is kept, nothing after
        for (int k = 0; k < 30; ++k) {
            op("set", "obj", 200 + k, "Label", ref(k), "");
            op("set", "view", 200 + k, "Visibility", ref(k), "");
            op("remove", "view", 200 + k, "", "", "");
            op("remove", "obj", 200 + k, "", "", "");
        }
        rows.push_back(append("user", "delete"));
        // an implicit recompute's: only what was recomputed
        op("set", "obj", 100, "Shape", ref(2), ref(16))->derived = true;
        rows.push_back(append("implicit", "<implicit recompute>"));
        // properties of the view alone
        op("set", "view", 100, "ShapeColor", ref(17), ref(18));
        op("set", "view", 101, "Visibility", ref(19), ref(20));
        rows.push_back(append("user", "look"));
        // a record, no op
        rows.push_back(append("recompute", "recompute"));

        using Fields = std::tuple<int64_t, int, std::string, std::string, long, std::string,
                                  std::string, std::string, std::string, std::string,
                                  std::string, std::string, bool, bool, int>;
        auto fields = [](const App::LogOp& o) {
            return Fields {o.txn, o.idx, o.op, o.ckind, o.cid, o.cname, o.ctype, o.prop,
                           o.ptype, o.meta, o.vbefore, o.vafter, o.derived, o.followed,
                           o.touched};
        };
        std::vector<size_t> counts;
        for (int64_t seq : rows) {
            std::vector<Fields> kept;
            for (const auto& o : store->ops(seq)) {
                if (o.ckind != "obj" || o.op != "set" || o.vafter.empty())
                    continue;
                kept.push_back(fields(o));
            }
            std::vector<Fields> asked;
            for (const auto& o : store->objectSets(seq))
                asked.push_back(fields(o));
            EXPECT_EQ(asked, kept) << "row " << seq;
            counts.push_back(asked.size());
        }
        EXPECT_EQ(counts, (std::vector<size_t> {44, 3, 0, 1, 0, 0}));
        EXPECT_TRUE(store->objectSets(rows.back() + 100).empty());
    }
    Base::FileInfo(path).deleteFile();
}

TEST_F(TransactionLogTest, opOwnersAndPagesAgreeWithTheRowsOps)
{
    // Register 649 item 11: the operations tree counts a row's owners in one
    // query and reads an owner's ops a page at a time. Each answer is the
    // row's ops, grouped or cut: the same counts, the same ops in idx order.
    const std::string path = Base::FileInfo::getTempFileName("txnlog-owners") + ".db";
    {
        auto store = App::TransactionStore::openSQLite(path);
        App::LogTransaction t;
        t.kind = "user";
        t.name = "mixed";
        t.origin = "python";
        std::vector<App::LogOp> ops;
        auto op = [&](const char* what, const char* ckind, long cid, const char* prop,
                      const char* before, const char* after) {
            App::LogOp o;
            o.op = what;
            o.ckind = ckind;
            o.cid = cid;
            o.prop = prop;
            o.vbefore = before;
            o.vafter = after;
            if (o.op == "create" || o.op == "remove") {
                o.cname = cid == 5 ? "Gone" : "Made";
                o.ctype = "Part::Box";
            }
            ops.push_back(o);
        };
        // object 7 changed; object 5 deleted, its content kept (a value
        // before only), its view provider's too; object 9 made; the document
        op("set", "obj", 7, "Length", "1", "2");
        op("set", "obj", 5, "Label", "Plate", "");
        op("set", "obj", 5, "Height", "10", "");
        op("set", "view", 5, "LineWidth", "2", "");
        op("remove", "view", 5, "", "", "");
        op("remove", "obj", 5, "", "", "");
        op("create", "obj", 9, "", "", "");
        op("set", "obj", 9, "Width", "", "3");
        op("set", "doc", 0, "Comment", "a", "b");
        for (int k = 0; k < 7; ++k)
            op("set", "obj", 7, ("P" + std::to_string(k)).c_str(), "x", "y");
        const int64_t seq = store->append(t, ops);

        const auto owners = store->opOwners(seq);
        // in the order the row first names them, once per kind and id
        ASSERT_EQ(owners.size(), 5U);
        EXPECT_EQ(owners[0].ckind, "obj");
        EXPECT_EQ(owners[0].cid, 7);
        EXPECT_EQ(owners[0].ops, 8);
        EXPECT_EQ(owners[0].oneSided, 0);
        EXPECT_EQ(owners[1].cid, 5);
        EXPECT_EQ(owners[1].ckind, "obj");
        EXPECT_EQ(owners[1].ops, 3);
        EXPECT_EQ(owners[1].removes, 1);
        EXPECT_EQ(owners[1].oneSided, 2);
        EXPECT_EQ(owners[1].cname, "Gone");
        EXPECT_EQ(owners[1].ctype, "Part::Box");
        EXPECT_EQ(owners[2].ckind, "view");
        EXPECT_EQ(owners[2].ops, 2);
        EXPECT_EQ(owners[2].oneSided, 1);
        EXPECT_EQ(owners[3].cid, 9);
        EXPECT_EQ(owners[3].creates, 1);
        EXPECT_EQ(owners[3].oneSided, 1);
        EXPECT_EQ(owners[4].ckind, "doc");

        // an owner's ops a page at a time, its create and remove left out
        auto idx = [](const std::vector<App::LogOp>& page) {
            std::vector<int> out;
            for (const auto& o : page)
                out.push_back(o.idx);
            return out;
        };
        std::vector<int> all;
        for (const auto& o : store->ops(seq)) {
            if (o.ckind == "obj" && o.cid == 7)
                all.push_back(o.idx);
        }
        const auto first = store->containerOps(seq, "obj", 7, 0, 3);
        const auto rest = store->containerOps(seq, "obj", 7, 3, 100);
        std::vector<int> paged = idx(first);
        for (int i : idx(rest))
            paged.push_back(i);
        EXPECT_EQ(first.size(), 3U);
        EXPECT_EQ(paged, all);
        EXPECT_EQ(first[0].prop, "Length");
        EXPECT_EQ(first[0].vafter, "2");
        const auto gone = store->containerOps(seq, "obj", 5, 0, 100);
        ASSERT_EQ(gone.size(), 2U);
        EXPECT_EQ(gone[0].op, "set");
        EXPECT_EQ(store->containerOps(seq, "view", 5, 0, 100).size(), 1U);
        EXPECT_EQ(store->containerOps(seq, "obj", 9, 0, 100).size(), 1U);

        // one op by its property: the deleted object's label as kept
        App::LogOp label;
        ASSERT_TRUE(store->findOp(seq, "obj", 5, "Label", label));
        EXPECT_EQ(label.vbefore, "Plate");
        EXPECT_FALSE(store->findOp(seq, "view", 5, "Label", label));
        EXPECT_FALSE(store->findOp(seq, "obj", 5, "NoSuchProperty", label));
    }
    Base::FileInfo(path).deleteFile();
}

namespace {

/// Where a saved document -- a file, or a folder -- holds one of `words`: its
/// members, what its history's tables have in text, and every value stored
/// there, unpacked.
std::vector<std::string> placesHolding(const std::string& saved, const std::string& tmp,
                                       const std::vector<std::string>& words)
{
    namespace fs = std::filesystem;
    std::vector<std::string> out;
    auto look = [&](const std::string& where, const std::string& bytes) {
        for (const auto& w : words) {
            if (bytes.find(w) != std::string::npos)
                out.push_back(where + ": " + w);
        }
    };
    auto utf8 = [](const fs::path& p) {
        const auto text = p.u8string();  // of char8_t since C++20
        return std::string(text.begin(), text.end());
    };
    std::map<std::string, std::string> members;
    if (fs::is_directory(fs::u8path(saved))) {
        for (const auto& e : fs::recursive_directory_iterator(fs::u8path(saved))) {
            if (!e.is_regular_file())
                continue;
            Base::ifstream in(Base::FileInfo(utf8(e.path())),
                              std::ios::in | std::ios::binary);
            members[utf8(e.path().filename())].assign(std::istreambuf_iterator<char>(in),
                                                           std::istreambuf_iterator<char>());
        }
    }
    else {
        zipios::ZipFile zip(saved);
        for (const auto& e : zip.entries()) {
            std::unique_ptr<std::istream> in(zip.getInputStream(e));
            members[e->getName()].assign(std::istreambuf_iterator<char>(*in),
                                         std::istreambuf_iterator<char>());
        }
    }
    bool history = false;
    for (const auto& m : members) {
        look(m.first, m.second);
        if (m.second.compare(0, 15, "SQLite format 3") != 0)
            continue;
        history = true;
        const std::string db = tmp + "places.db";
        {
            Base::ofstream copy(Base::FileInfo(db), std::ios::out | std::ios::binary);
            copy.write(m.second.data(), static_cast<std::streamsize>(m.second.size()));
        }
        sqlite3* open = nullptr;
        EXPECT_EQ(sqlite3_open(db.c_str(), &open), SQLITE_OK);
        auto each = [&](const std::string& sql, const std::function<void(sqlite3_stmt*)>& row) {
            sqlite3_stmt* s = nullptr;
            EXPECT_EQ(sqlite3_prepare_v2(open, sql.c_str(), -1, &s, nullptr), SQLITE_OK) << sql;
            while (s && sqlite3_step(s) == SQLITE_ROW)
                row(s);
            sqlite3_finalize(s);
        };
        std::vector<std::string> tables;
        each("SELECT name FROM sqlite_master WHERE type='table'", [&](sqlite3_stmt* s) {
            tables.emplace_back(reinterpret_cast<const char*>(sqlite3_column_text(s, 0)));
        });
        for (const auto& t : tables) {
            each("SELECT * FROM " + t, [&](sqlite3_stmt* s) {
                for (int c = 0; c < sqlite3_column_count(s); ++c) {
                    if (const void* data = sqlite3_column_blob(s, c))
                        look("history " + t + "." + sqlite3_column_name(s, c),
                             std::string(static_cast<const char*>(data),
                                         static_cast<size_t>(sqlite3_column_bytes(s, c))));
                }
            });
        }
        sqlite3_close(open);
        Base::FileInfo(db).deleteFile();
    }
    EXPECT_TRUE(history) << saved;
    return out;
}

/// The same of every value `log` has stored
std::vector<std::string> valuesHolding(App::TransactionLog& log,
                                       const std::vector<std::string>& words)
{
    std::vector<std::string> out;
    for (const char* enc : {"raw", "zstd", "delta"}) {
        for (const auto& hash : log.store().entitiesStoredAs(enc)) {
            std::string bytes;
            EXPECT_TRUE(log.readBytes(hash, bytes)) << hash;
            for (const auto& w : words) {
                if (bytes.find(w) != std::string::npos)
                    out.push_back(hash + ": " + w);
            }
        }
    }
    return out;
}

std::string joined(const std::vector<std::string>& list)
{
    std::string out;
    for (const auto& s : list)
        out += s + "\n";
    return out;
}

} // namespace

TEST_F(TransactionLogTest, aVersionOpenedLeavesTheLogItsDocumentsName)
{
    // Found with register 987: a version opened, by the user or for a merge,
    // wrote its own name over the document's in the log both write to, and
    // the recovery after a crash opened the document under that one.
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const int64_t first = doc()->snapshotToLog();
    edit(doc(), "two", [&]() { featureOf(doc(), "Obj")->Integer.setValue(2); });
    const std::string path = tmp() + "txnlog-names.TStd";
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    const std::string label = doc()->Label.getValue();
    ASSERT_EQ(log().store().getMeta("file"), path);
    App::Document* version = doc()->openVersion(first, false);
    ASSERT_TRUE(version);
    ASSERT_NE(version, doc());
    version->getTransactionLog()->flush();
    log().flush();
    EXPECT_EQ(log().store().getMeta("file"), path);
    EXPECT_EQ(log().store().getMeta("label"), label);
    App::GetApplication().closeDocument(version->getName());
}

TEST_F(TransactionLogTest, noFolderLeavesWithADocument)
{
    // Register 987: a saved document said in what folder it was, which script
    // saved it, where the files attached to it and the copies merged into it
    // had been, and what a failed recompute said of a file. Saved as a file and
    // as a folder, no byte of it names one of those folders.
    namespace fs = std::filesystem;
    App::DocumentParams::setTransactionLog(2);   // embedded
    const std::vector<std::string> words {"zz saving", "zz-attached", "zz-merged", "zz-failed",
                                          "zz-script"};
    std::map<std::string, std::string> dir;
    for (const auto& w : words) {
        dir[w] = tmp() + w + "/";
        fs::create_directories(fs::u8path(dir[w]));
    }
    const std::string note = dir["zz-attached"] + "note.txt";
    {
        Base::ofstream f(Base::FileInfo(note), std::ios::out | std::ios::binary);
        f << "attached\n";
    }
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    for (const bool folder : {false, true}) {
        SCOPED_TRACE(folder ? "a folder" : "a file");
        const std::string path = dir["zz saving"] + (folder ? "ours.d" : "ours.TStd");
        const std::string theirs = dir["zz-merged"] + (folder ? "copy2.TStd" : "copy.TStd");
        if (folder)
            fs::create_directories(fs::u8path(path));
        const App::SaveTrigger script("python:" + dir["zz-script"] + "save.py:20");
        ASSERT_TRUE(doc()->saveAs(path.c_str()));
        ASSERT_TRUE(doc()->saveCopy(theirs.c_str()));
        {
            auto other = App::GetApplication().openDocument(theirs.c_str());
            ASSERT_TRUE(other);
            other->setUndoMode(1);
            edit(other, "theirs", [&]() {
                featureOf(other, "Obj")->Integer.setValue(folder ? 9 : 5);
            });
            ASSERT_TRUE(other->save());
            App::GetApplication().closeDocument(other->getName());
            App::GetApplication().setActiveDocument(doc());
        }
        const auto result = doc()->importFork(theirs);
        ASSERT_EQ(result.rows, 1) << result.reason;
        ASSERT_GT(doc()->mergeBranch(result.branch).seq, 0);
        EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), folder ? 9 : 5);
        const std::string holder = folder ? "Holder2" : "Holder";
        edit(doc(), "attach", [&]() {
            auto obj = doc()->addObject("App::DocumentObjectFileIncluded", holder.c_str());
            dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
                ->setValue(note.c_str());
        });
        edit(doc(), "fails", [&]() {
            auto obj = doc()->addObject("App::FeaturePython", folder ? "Fails2" : "Fails");
            Base::PyGILStateLocker lock;
            Base::Interpreter().runString(("class TxnLogFails:\n"
                                           "    def execute(self, obj):\n"
                                           // raw: a folder of Windows has a \t in it
                                           "        raise RuntimeError(r'cannot read "
                                           // long: such a row's record is stored packed
                                           + dir["zz-failed"] + "data.csv' + ' again' * 40)\n").c_str());
            dynamic_cast<App::PropertyPythonObject*>(obj->getPropertyByName("Proxy"))
                ->setValue(Base::Interpreter().runStringObject("TxnLogFails()"));
        });
        doc()->recompute();
        ASSERT_TRUE(doc()->save());
        EXPECT_EQ(joined(placesHolding(path, tmp(), words)), "");
        // Again and again: a folder's history is brought up to date in place,
        // and what a row said before must not stay in the file's free space
        for (int i = 0; i < 12; ++i) {
            edit(doc(), ("read " + dir["zz-failed"] + "more " + std::to_string(i)).c_str(), [&]() {
                featureOf(doc(), "Obj")->String.setValue(std::string(20 * i, 'a' + i).c_str());
                doc()->getObject(folder ? "Fails2" : "Fails")->touch();
            });
            doc()->recompute();
            ASSERT_TRUE(doc()->save());
            EXPECT_EQ(joined(placesHolding(path, tmp(), words)), "") << "save " << i;
        }

        // The running program still knows, for the recovery and for whoever asks
        EXPECT_EQ(log().store().getMeta("file"), std::string(doc()->FileName.getValue()));
        EXPECT_EQ(dynamic_cast<App::PropertyFileIncluded*>(
                      doc()->getObject(holder.c_str())->getPropertyByName("File"))
                      ->getOriginalFileName(), note);

        // Opened, what is stored in its history, unpacked: nor there
        const std::string again = tmp() + (folder ? "again.d" : "again.TStd");
        fs::copy(fs::u8path(path), fs::u8path(again), fs::copy_options::recursive);
        auto opened = App::GetApplication().openDocument(again.c_str());
        ASSERT_TRUE(opened);
        opened->getTransactionLog()->flush();
        // (as paths: on Windows the document's is written with '/')
        const std::string as = opened->getTransactionLog()->store().getMeta("file");
        EXPECT_TRUE(fs::u8path(as) == fs::u8path(again))
            << "what a recovery opens the document as: " << as << ", not " << again;
        EXPECT_EQ(joined(valuesHolding(*opened->getTransactionLog(), words)), "");
        bool failed = false;
        for (const auto& row : opened->getTransactionLog()->store().transactions()) {
            failed = failed || row.script.find("cannot read data.csv again") != std::string::npos;
            for (const auto& w : words)
                EXPECT_EQ(row.script.find(w), std::string::npos) << row.seq << ": " << row.script;
        }
        EXPECT_TRUE(failed) << "no row records the failed recompute";
        auto file = dynamic_cast<App::PropertyFileIncluded*>(
            opened->getObject(holder.c_str())->getPropertyByName("File"));
        EXPECT_EQ(file->getOriginalFileName(), "note.txt");
        Base::FileInfo held(file->getValue());
        EXPECT_TRUE(held.exists());
        EXPECT_TRUE(opened->getObject(folder ? "Fails2" : "Fails")->isError());
        App::GetApplication().closeDocument(opened->getName());
        App::GetApplication().setActiveDocument(doc());
    }
}

TEST_F(TransactionLogTest, whatAnOlderProgramSavedIsCleanedAgain)
{
    // Register 987: a document saved without folders, then used and saved by a
    // program from before, has some again. That program leaves the mark of the
    // save before it as it was; the values are looked through all the same.
    App::DocumentParams::setTransactionLog(2);   // embedded
    const std::string note = tmp() + "note.txt";
    {
        Base::ofstream f(Base::FileInfo(note), std::ios::out | std::ios::binary);
        f << "attached\n";
    }
    edit(doc(), "attach", [&]() {
        auto obj = doc()->addObject("App::DocumentObjectFileIncluded", "Holder");
        dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
            ->setValue(note.c_str());
    });
    const std::string path = tmp() + "txnlog-older.d";
    std::filesystem::create_directories(std::filesystem::u8path(path));
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_EQ(joined(placesHolding(path, tmp(), {"zz-older"})), "");
    App::GetApplication().closeDocument(doc()->getName());
    int written = 0;
    {
        auto store = App::TransactionStore::openSQLite(path + "/History.db");
        for (const char* enc : {"raw", "zstd"}) {
            for (const auto& hash : store->entitiesStoredAs(enc)) {
                App::LogEntity e;
                ASSERT_TRUE(store->getEntity(hash, e));
                const std::string name = "original=\"note.txt\"";
                const size_t at = e.enc == "raw" ? e.data.find(name) : std::string::npos;
                if (at == std::string::npos)
                    continue;
                e.data.replace(at, name.size(), "original=\"/zz-older/note.txt\"");
                store->reencodeEntity(hash, "raw", "", e.data);
                ++written;
            }
        }
        // ... under a number of its own, the save's name as `Version` has it
        store->setMeta("version_counter",
                       std::to_string(std::stoll(store->getMeta("version_counter")) + 1));
    }
    ASSERT_GT(written, 0);
    ASSERT_NE(joined(placesHolding(path, tmp(), {"zz-older"})), "");
    auto opened = App::GetApplication().openDocument(path.c_str());
    ASSERT_TRUE(opened);
    ASSERT_GT(opened->getTransactionLog()->store().transactions().size(), 1U) << "its history";
    opened->setUndoMode(1);
    edit(opened, "later", [&]() { opened->addObject("App::FeatureTest", "Later"); });
    ASSERT_TRUE(opened->save());
    EXPECT_EQ(joined(placesHolding(path, tmp(), {"zz-older"})), "");
    App::GetApplication().closeDocument(opened->getName());
}

TEST_F(TransactionLogTest, aLogSavedBeforeIsCleanedAndMergesBothWays)
{
    // Register 987: the values a log stored before keep their hash, by which
    // rows, versions and other copies know them, and lose the folder in their
    // text, once, before a copy leaves in a file -- also what is kept as a
    // delta on one, and what is put into a log cleaned already.
    App::DocumentParams::setTransactionLog(2);   // embedded
    edit(doc(), "create", [&]() { make("Obj")->Integer.setValue(1); });
    const std::string ours = tmp() + "txnlog-old-ours.TStd";
    const std::string theirs = tmp() + "txnlog-old-theirs.TStd";
    ASSERT_TRUE(doc()->saveAs(ours.c_str()));

    const std::string rest(400, 'x');
    const std::string old = "<FileIncluded hash=\"ab\" name=\"n.txt\" original=\"/home/zz-old/n.txt\"/>"
        + rest;
    const std::string on = old + " and more";
    std::string patch;
    ASSERT_TRUE(App::TransactionLog::deltaEncode(on, old, patch));
    auto put = [&](const std::string& text, const char* enc, const std::string& base,
                   const std::string& data) {
        App::LogEntity e;
        e.hash = App::hashBytes(text);
        e.kind = "prop";
        e.enc = enc;
        e.base = base;
        e.size = text.size();
        e.data = data;
        log().store().putEntity(e);
        if (!base.empty())
            log().store().addRef(e.hash, App::LogRef {base, "base", ""});
        return e.hash;
    };
    const std::string oldHash = put(old, "raw", "", old);
    const std::string onHash = put(on, "delta", oldHash, patch);
    // Short ones: stored as they are, whole or not
    const std::string little = "<FileIncluded original=\"/zz-old/m.txt\"/>";
    ASSERT_TRUE(App::TransactionLog::deltaEncode(little + "1", little, patch));
    const std::string littleHash = put(little, "raw", "", little);
    const std::string onLittleHash = put(little + "1", "delta", littleHash, patch);
    // As a log from before is opened: not known to be clean
    log().closeStore();
    ASSERT_TRUE(log().reopenStore());
    std::string bytes;
    ASSERT_TRUE(log().readBytes(onHash, bytes));
    ASSERT_EQ(bytes, on);
    App::CapturedValue value;
    ASSERT_TRUE(log().readValue(oldHash, value));
    EXPECT_EQ(value.fragment.find("/home"), std::string::npos) << "read as a save writes it now";

    // A copy that is not cleaned, by a hand of its own, and one row in it
    log().flush();
    edit(doc(), "ours", [&]() { featureOf(doc(), "Obj")->String.setValue("ours"); });
    ASSERT_TRUE(doc()->saveCopy(theirs.c_str()));
    ASSERT_TRUE(log().readBytes(oldHash, bytes));
    EXPECT_EQ(bytes.size(), old.size());
    EXPECT_EQ(bytes.find("zz-old"), std::string::npos);
    EXPECT_NE(bytes.find("original=\"n.txt\""), std::string::npos);
    ASSERT_TRUE(log().readBytes(onHash, bytes));
    EXPECT_EQ(bytes.size(), on.size());
    EXPECT_EQ(bytes.substr(bytes.size() - 9), " and more");
    EXPECT_EQ(bytes.find("zz-old"), std::string::npos);
    for (const auto& hash : {littleHash, onLittleHash}) {
        ASSERT_TRUE(log().readBytes(hash, bytes));
        EXPECT_EQ(bytes.find("zz-old"), std::string::npos) << bytes;
    }

    // Theirs as an old program left it: the folder in the values it has
    {
        auto other = App::GetApplication().openDocument(theirs.c_str());
        ASSERT_TRUE(other);
        other->setUndoMode(1);
        auto& other_log = *other->getTransactionLog();
        other_log.flush();
        other_log.store().reencodeEntity(oldHash, "raw", "", old);
        edit(other, "theirs", [&]() { featureOf(other, "Obj")->Integer.setValue(5); });
        // Theirs merged here, a store not cleaned into one that is ...
        ASSERT_TRUE(doc()->save());
        ASSERT_TRUE(other->save());
        App::GetApplication().closeDocument(other->getName());
        App::GetApplication().setActiveDocument(doc());
    }
    const auto in = doc()->importFork(theirs);
    ASSERT_EQ(in.rows, 1) << in.reason;
    ASSERT_GT(doc()->mergeBranch(in.branch).seq, 0);
    EXPECT_EQ(featureOf(doc(), "Obj")->Integer.getValue(), 5);
    EXPECT_EQ(std::string(featureOf(doc(), "Obj")->String.getValue()), "ours");
    ASSERT_TRUE(doc()->save());
    EXPECT_EQ(joined(valuesHolding(log(), {"zz-old"})), "");

    // ... and ours there
    edit(doc(), "ours again", [&]() { featureOf(doc(), "Obj")->String.setValue("again"); });
    ASSERT_TRUE(doc()->save());
    {
        auto other = App::GetApplication().openDocument(theirs.c_str());
        ASSERT_TRUE(other);
        other->setUndoMode(1);
        const auto back = other->importFork(ours);
        ASSERT_FALSE(back.branch.empty()) << back.reason;
        ASSERT_GT(other->mergeBranch(back.branch).seq, 0);
        EXPECT_EQ(std::string(featureOf(other, "Obj")->String.getValue()), "again");
        EXPECT_EQ(featureOf(other, "Obj")->Integer.getValue(), 5);
        ASSERT_TRUE(other->save());
        EXPECT_EQ(joined(valuesHolding(*other->getTransactionLog(), {"zz-old"})), "");
        App::GetApplication().closeDocument(other->getName());
        App::GetApplication().setActiveDocument(doc());
    }
    for (const auto& path : {ours, theirs})
        EXPECT_EQ(joined(placesHolding(path, tmp(), {"zz-old"})), "") << path;
}

/* What a restore to a version cannot take back is given back by name, and
 * keeps what it had (register 1282). The document is a file opened again,
 * so that the version's values are read from its log and nowhere else.
 */
class TransactionLogRestoreTest: public TransactionLogTest
{
protected:
    void SetUp() override
    {
        TransactionLogTest::SetUp();
        App::DocumentParams::setTransactionLog(2);  // in the file
        doc()->openTransaction("create");
        auto obj = make("Obj");
        obj->Label.setValue("Bracket");
        obj->addDynamicProperty("App::PropertyFileIncluded", "File");
        obj->addDynamicProperty("App::PropertyInteger", "Extra");
        doc()->commitTransaction();
        change("first", 1);
        _path = tmp() + "restored.TStd";
        ASSERT_TRUE(doc()->saveAs(_path.c_str()));
        change("second", 2);
        ASSERT_TRUE(doc()->save());
        ASSERT_EQ(state(), "2 second second second.txt 2");
    }

    void open()
    {
        App::GetApplication().closeDocument(_docName.c_str());
        _doc = App::GetApplication().openDocument(_path.c_str(), false);
        ASSERT_TRUE(_doc);
        _docName = _doc->getName();
        _doc->setUndoMode(1);
        log().flush();
        const auto versions = log().store().versions();
        ASSERT_GE(versions.size(), 2u);
        _first = versions.front().num;
    }

    App::FeatureTest* obj()
    {
        return static_cast<App::FeatureTest*>(doc()->getObject("Obj"));
    }

    void change(const std::string& text, int number)
    {
        const std::string source = tmp() + text + ".txt";
        {
            Base::ofstream out(Base::FileInfo(source), std::ios::out | std::ios::binary);
            out << text;
        }
        doc()->openTransaction("change");
        obj()->Integer.setValue(number);
        obj()->String.setValue(text);
        static_cast<App::PropertyFileIncluded*>(obj()->getPropertyByName("File"))
            ->setValue(source.c_str(), (text + ".txt").c_str());
        static_cast<App::PropertyInteger*>(obj()->getPropertyByName("Extra"))->setValue(number);
        doc()->commitTransaction();
    }

    /// The object's values: two of its own, a file's content and name, one added
    std::string state()
    {
        auto file = static_cast<App::PropertyFileIncluded*>(obj()->getPropertyByName("File"));
        std::ostringstream content;
        content << Base::ifstream(Base::FileInfo(file->getValue()), std::ios::in | std::ios::binary)
                       .rdbuf();
        auto extra = dynamic_cast<App::PropertyInteger*>(obj()->getPropertyByName("Extra"));
        return std::to_string(obj()->Integer.getValue()) + " " + obj()->String.getValue() + " "
            + content.str() + " " + file->getBaseFileName() + " "
            + (extra ? std::to_string(extra->getValue()) : std::string("none"));
    }

    /// The value of `prop` with `was` in it: in the log as `text` from now on
    void setLogged(const char* prop, const char* was, const std::string& text)
    {
        std::string hash;
        for (const auto& t : log().store().transactions()) {
            for (const auto& op : log().store().ops(t.seq)) {
                App::CapturedValue value;
                if (op.op == "set" && op.prop == prop && !op.vbefore.empty()
                        && log().readValue(op.vbefore, value)
                        && value.fragment.find(was) != std::string::npos)
                    hash = op.vbefore;
            }
        }
        ASSERT_EQ(hash.size(), 40u) << prop;
        const std::string sql = "UPDATE entity SET enc='raw',base=NULL,size="
            + std::to_string(text.size()) + ",data=CAST('" + text + "' AS BLOB) WHERE hash=X'"
            + hash + "'";
        rawSql(_doc->TransientDir.getStrValue() + "/history/log.db", sql.c_str());
    }

    void loseTheFile()
    {
        setLogged("File", "first.txt",
                  "<FileIncluded hash=\"00000000000000000000000000000000000000aa\""
                  " name=\"first.txt\"/>\n");
    }

    std::vector<App::NotRestored> restore()
    {
        std::vector<App::NotRestored> left;
        EXPECT_TRUE(doc()->restoreVersion(_first, {}, &left));
        std::sort(left.begin(), left.end(), [](const auto& a, const auto& b) {
            return a.property < b.property;
        });
        return left;
    }

    std::string _path;
    int64_t _first {0};
};

/// The errors and warnings of the report view that have a text in them
class RestoreHeard: public Base::ILogger
{
public:
    explicit RestoreHeard(const char* text)
        : _text(text)
    {
        Base::Console().AttachObserver(this);
    }
    ~RestoreHeard() override
    {
        Base::Console().DetachObserver(this);
    }
    void SendLog(const std::string&, const std::string& msg, Base::LogStyle level,
                 Base::IntendedRecipient, Base::ContentType) override
    {
        if ((level == Base::LogStyle::Warning || level == Base::LogStyle::Error)
                && msg.find(_text) != std::string::npos)
            said.push_back(msg);
    }
    const char* Name() override
    {
        return "TxnRestoreHeard";
    }
    std::vector<std::string> said;

private:
    std::string _text;
};

TEST_F(TransactionLogRestoreTest, aRestoreThatTakesAllBackLeavesNothing)
{
    open();
    RestoreHeard heard("not taken back");
    EXPECT_TRUE(restore().empty());
    EXPECT_EQ(state(), "1 first first first.txt 1");
    EXPECT_TRUE(heard.said.empty()) << heard.said.front();
}

TEST_F(TransactionLogRestoreTest, whatStayedIsNamedAndHasWhatItHad)
{
    open();
    loseTheFile();
    setLogged("String", "first", "<String valu");
    RestoreHeard heard("not taken back");
    const auto left = restore();
    ASSERT_EQ(left.size(), 2u);
    for (const auto& each : left) {
        EXPECT_EQ(each.object, "Obj");
        EXPECT_EQ(each.label, "Bracket");
        EXPECT_FALSE(each.why.empty());
    }
    EXPECT_EQ(left[0].property, "File");
    EXPECT_EQ(left[1].property, "String");
    EXPECT_EQ(state(), "1 second second second.txt 1") << "the rest is the version's";
    ASSERT_EQ(heard.said.size(), 2u) << "each once in the report view";
    for (const auto& line : heard.said)
        EXPECT_NE(line.find("Bracket"), std::string::npos) << line;
    // One step, and taken back whole
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(state(), "2 second second second.txt 2");
    ASSERT_TRUE(doc()->redo());
    EXPECT_EQ(state(), "1 second second second.txt 1");
}

TEST_F(TransactionLogRestoreTest, aValueOfAPropertyThatIsNotThereIsNamed)
{
    open();
    rawSql(_doc->TransientDir.getStrValue() + "/history/log.db",
           "INSERT INTO name(text) VALUES('Vanished');"
           "UPDATE op SET prop=(SELECT id FROM name WHERE text='Vanished')"
           " WHERE op='set' AND prop=(SELECT id FROM name WHERE text='Extra')");
    const auto left = restore();
    ASSERT_EQ(left.size(), 1u);
    EXPECT_EQ(left[0].object, "Obj");
    EXPECT_EQ(left[0].property, "Vanished");
    EXPECT_NE(left[0].why.find("no such property"), std::string::npos) << left[0].why;
    EXPECT_EQ(state(), "1 first first first.txt 2");
}

// With no rows between, the version is read whole
TEST_F(TransactionLogRestoreTest, whatStayedIsNamedWhereTheVersionIsReadWhole)
{
    doc()->nameLogVersion(log().store().versions().front().num, "kept");
    change("third", 3);
    ASSERT_TRUE(doc()->save());
    open();
    loseTheFile();
    const auto versions = log().store().versions();
    ASSERT_GE(versions.size(), 3u);
    ASSERT_GT(doc()->trimBranch("main", versions.back().num), 0u);
    const auto left = restore();
    ASSERT_EQ(left.size(), 1u);
    EXPECT_EQ(left[0].object, "Obj");
    EXPECT_EQ(left[0].label, "Bracket");
    EXPECT_EQ(left[0].property, "File");
    EXPECT_EQ(state(), "1 first third third.txt 1");
}

/// A restore or a merge brings the objects a version or a branch has, and no
/// more (register 1500): writing the list of an origin's axes and planes read
/// for it first, which made them, and they stayed with nothing holding them
class TransactionLogOriginTest: public TransactionLogTest
{
protected:
    void SetUp() override
    {
        TransactionLogTest::SetUp();
        App::DocumentParams::setTransactionLog(2);
        doc()->openTransaction("create");
        make("Obj");
        doc()->commitTransaction();
        ASSERT_TRUE(doc()->saveAs((tmp() + "origin.TStd").c_str()));
        _before = newest();
    }

    /// A part whose origin has its axes and planes, and one whose has them not
    void addParts()
    {
        doc()->openTransaction("parts");
        auto asked = doc()->addObject("App::Part", "Asked");
        _label = origin(asked)->getX()->Label.getStrValue();
        auto lazy = doc()->addObject("App::Part", "Lazy");
        doc()->commitTransaction();
        // a name another branch has is not given again
        _asked = asked->getNameInDocument();
        _lazy = lazy->getNameInDocument();
        _with = names();
        ASSERT_EQ(std::count(_with.begin(), _with.end(), ' '), 12) << _with;
    }

    static App::Origin* origin(App::DocumentObject* part)
    {
        return part->getExtensionByType<App::OriginGroupExtension>()->getOrigin();
    }

    int64_t newest()
    {
        log().flush();
        return log().store().versions().back().num;
    }

    std::string names()
    {
        std::set<std::string> sorted;
        for (auto obj : doc()->getObjects())
            sorted.insert(obj->getNameInDocument());
        std::string all;
        for (const auto& name : sorted)
            all += name + " ";
        return all;
    }

    /// The parts are what they were, and a lazy origin still makes its own
    void checkParts()
    {
        EXPECT_EQ(names(), _with);
        auto asked = doc()->getObject(_asked.c_str());
        auto lazy = doc()->getObject(_lazy.c_str());
        ASSERT_TRUE(asked && lazy);
        EXPECT_EQ(origin(asked)->OriginFeatures.getSize(), 7);
        // a stray one had taken it, and this one got a number
        EXPECT_EQ(origin(asked)->getX()->Label.getStrValue(), _label);
        EXPECT_EQ(origin(lazy)->OriginFeatures.getSize(), 0);
        const auto count = doc()->getObjects().size();
        doc()->openTransaction("ask");
        EXPECT_TRUE(origin(lazy)->getX());
        doc()->commitTransaction();
        EXPECT_EQ(doc()->getObjects().size(), count + 7);
    }

    int64_t _before {0};
    std::string _with;   // the names of all objects, with the parts
    std::string _label;  // of the X axis
    std::string _asked;
    std::string _lazy;
};

TEST_F(TransactionLogOriginTest, aRestoredVersionHasNoAxesOfItsOwn)
{
    addParts();
    ASSERT_TRUE(doc()->save());
    const int64_t with = newest();
    ASSERT_TRUE(doc()->restoreVersion(_before));
    EXPECT_EQ(names(), "Obj ");
    ASSERT_TRUE(doc()->restoreVersion(with));
    EXPECT_EQ(names(), _with);
    ASSERT_TRUE(doc()->undo());
    EXPECT_EQ(names(), "Obj ");
    ASSERT_TRUE(doc()->redo());
    checkParts();
}

// With no rows between, the version is read whole
TEST_F(TransactionLogOriginTest, norHasOneThatIsReadWhole)
{
    addParts();
    ASSERT_TRUE(doc()->save());
    const int64_t with = newest();
    doc()->nameLogVersion(with, "kept");
    doc()->openTransaction("remove");
    doc()->removeObject("Asked");
    doc()->removeObject("Lazy");
    doc()->commitTransaction();
    ASSERT_TRUE(doc()->save());
    ASSERT_EQ(names(), "Obj ");
    ASSERT_GT(doc()->trimBranch("main", newest()), 0u);
    ASSERT_TRUE(doc()->restoreVersion(with));
    checkParts();
}

TEST_F(TransactionLogOriginTest, norHasAMergedBranch)
{
    for (const bool forward : {true, false}) {
        SCOPED_TRACE(forward ? "nothing of ours changed" : "both changed");
        const std::string side = forward ? "side" : "other";
        doc()->createBranch(side);
        addParts();
        ASSERT_TRUE(doc()->switchBranch("main"));
        EXPECT_EQ(names(), "Obj ");
        if (!forward) {
            // Both have changed since: the merge writes object by object
            doc()->openTransaction("ours");
            static_cast<App::FeatureTest*>(doc()->getObject("Obj"))->Integer.setValue(7);
            doc()->commitTransaction();
        }
        ASSERT_GT(doc()->mergeBranch(side).seq, 0);
        checkParts();
        while (names() != "Obj ")
            ASSERT_TRUE(doc()->undo());
    }
}
