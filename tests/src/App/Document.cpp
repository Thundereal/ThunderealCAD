// SPDX-License-Identifier: LGPL-2.1-or-later

#include "gtest/gtest.h"
#include <gmock/gmock.h>

#include <filesystem>
#include <fstream>
#include <memory>
#include <thread>
#ifdef _WIN32
#include <process.h>
#include <windows.h>
#else
#include <unistd.h>
#endif

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/DocumentParams.h"
#include "App/FileBlobManager.h"
#include "App/Link.h"
#include "App/SaveBackupHook.h"
#include "App/PropertyLinks.h"
#include "App/StringHasher.h"
#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include "Base/UnitsApi.h"
#include "Base/Writer.h"
#include <src/App/InitApplication.h>

using ::testing::Eq;
using ::testing::Ne;

// NOLINTBEGIN(readability-magic-numbers)

class FakeWriter: public Base::Writer
{
    void writeFiles() override
    {}
    std::ostream& Stream() override
    {
        return std::cout;
    }
};

class DocumentTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _docName = App::GetApplication().getUniqueDocumentName("test");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_docName.c_str());
    }

    App::Document* doc()
    {
        return _doc;
    }

private:
    std::string _docName;
    App::Document* _doc {};
};


// The document's own list, which files hold, says what the menus say in English,
// for each system there is (register 1499). No translation is loaded here
TEST_F(DocumentTest, unitSystemsByTheirEnglishText)
{
    const auto texts = doc()->UnitSystem.getEnumVector();
    ASSERT_EQ(texts.size(), static_cast<std::size_t>(Base::UnitSystem::NumUnitSystemTypes));
    for (std::size_t i = 0; i < texts.size(); ++i) {
        EXPECT_EQ(texts[i], Base::UnitsApi::getDescription(static_cast<Base::UnitSystem>(i)));
    }
}

TEST_F(DocumentTest, addStringHasherIndicatesUnwrittenWhenNew)
{
    // Arrange
    App::StringHasherRef hasher(new App::StringHasher);

    // Act
    auto addResult = doc()->addStringHasher(hasher);

    // Assert
    EXPECT_TRUE(addResult.first);
    EXPECT_THAT(addResult.second, Ne(-1));
}

TEST_F(DocumentTest, addStringHasherIndicatesAlreadyWritten)
{
    // Arrange
    App::StringHasherRef hasher(new App::StringHasher);
    doc()->addStringHasher(hasher);

    // Act
    auto addResult = doc()->addStringHasher(hasher);

    // Assert
    EXPECT_FALSE(addResult.first);
}

TEST_F(DocumentTest, getStringHasherGivesExpectedHasher)
{
    // Arrange
    App::StringHasherRef hasher(new App::StringHasher);
    auto pair = doc()->addStringHasher(hasher);
    int index = pair.second;

    // Act
    auto foundHasher = doc()->getStringHasher(index);

    // Assert
    EXPECT_EQ(hasher, foundHasher);
}

TEST_F(DocumentTest, liveImportUserEditExemptsTreeRankByIdentity)
{
    // Arrange: an object that exists before the document goes live, so
    // its creation is not what the guard refuses; then a user command's
    // scope over a document a progressive import is still filling.
    auto obj = doc()->addObject("App::FeatureTest", "obj");
    ASSERT_NE(obj, nullptr);
    doc()->setStatus(App::Document::LiveImport, true);
    {
        App::Document::UserEditGuard guard;

        // Act / Assert: the tree view's rank bookkeeping is not an edit
        // (it is what the tree writes from its own timer, which a
        // command's nested event loop lets run inside the guard) ...
        EXPECT_NO_THROW(obj->TreeRank.setValue(7));
        EXPECT_EQ(obj->TreeRank.getValue(), 7);
        // ... showing and hiding is looking ...
        EXPECT_NO_THROW(obj->Visibility.setValue(false));
        // ... a view provider property changing reaches here as a touch of
        // the object's ViewObject mirror, and presentation is allowed ...
        EXPECT_NO_THROW(obj->ViewObject.touch());
        // ... and anything else is refused, as an abort rather than an
        // error so the command adds no dialog.
        EXPECT_THROW(obj->Label.setValue("renamed"), Base::AbortException);
    }
    // Outside a command scope the live document is writable by the
    // import itself.
    EXPECT_NO_THROW(obj->Label.setValue("filled"));
    doc()->setStatus(App::Document::LiveImport, false);
}

// A progressive import keeps the labels it writes, duplicates included, as
// the synchronous import does; the LiveImport the GUI keeps on a load it is
// finishing is no import, and a label set then -- a script after the open, a
// converter on open -- is made unique as any edit's is.
TEST_F(DocumentTest, liveImportKeepsDuplicateLabelsButALiveLoadDoesNot)
{
    auto first = doc()->addObject("App::FeatureTest", "first");
    auto second = doc()->addObject("App::FeatureTest", "second");
    ASSERT_NE(first, nullptr);
    ASSERT_NE(second, nullptr);
    first->Label.setValue("Part");

    doc()->setStatus(App::Document::LiveImport, true);
    second->Label.setValue("Part");
    EXPECT_STREQ(second->Label.getValue(), "Part");

    second->Label.setValue("second");
    doc()->setStatus(App::Document::LiveLoad, true);
    second->Label.setValue("Part");
    EXPECT_STRNE(second->Label.getValue(), "Part");

    doc()->setStatus(App::Document::LiveLoad, false);
    doc()->setStatus(App::Document::LiveImport, false);
}

// A load is the program filling a document in, also when a command started
// it: File > Open runs the whole restore under that command's guard, with the
// document live for exactly as long, and every object of the file was refused.
TEST_F(DocumentTest, liveImportUserEditSuspendedForTheLoadItself)
{
    doc()->setStatus(App::Document::LiveImport, true);
    {
        // Arrange: the command that asked for the load
        App::Document::UserEditGuard command;
        EXPECT_THROW(doc()->addObject("App::FeatureTest", "refused"), Base::AbortException);
        {
            // Act: the load
            App::Document::UserEditSuspend loading;

            // Assert: what the load creates and writes arrives ...
            App::DocumentObject* obj = nullptr;
            EXPECT_NO_THROW(obj = doc()->addObject("App::FeatureTest", "loaded"));
            ASSERT_NE(obj, nullptr);
            EXPECT_NO_THROW(obj->Label.setValue("restored"));
            EXPECT_FALSE(App::Document::isUserEditing());
            {
                // ... a command the user clicks while the load pumps events
                // is still refused ...
                App::Document::UserEditGuard clicked;
                EXPECT_THROW(obj->Label.setValue("edited"), Base::AbortException);
                EXPECT_THROW(doc()->removeObject("loaded"), Base::AbortException);
            }
            // ... and its leaving does not put the load under a guard.
            EXPECT_NO_THROW(obj->Label.setValue("restored further"));
        }
        // The load over, the rest of the command is a command again.
        EXPECT_TRUE(App::Document::isUserEditing());
        EXPECT_THROW(doc()->addObject("App::FeatureTest", "refusedAgain"), Base::AbortException);
    }
    EXPECT_FALSE(App::Document::isUserEditing());
    doc()->setStatus(App::Document::LiveImport, false);
}

// What the user clicks while a command's import runs is refused, and neither
// that click's guard nor the importing command's takes the import back (1483)
TEST_F(DocumentTest, liveImportStepOutlivesTheClicksRefusedMeanwhile)
{
    auto& app = App::GetApplication();
    doc()->setUndoMode(1);
    doc()->clearUndos();
    doc()->setStatus(App::Document::LiveImport, true);
    app.setActiveTransaction("Import");
    {
        App::Document::UserEditGuard command;
        App::Document::UserEditSuspend loading;
        for (const char* name : {"first", "second"}) {
            ASSERT_NE(doc()->addObject("App::FeatureTest", name), nullptr);
            App::Document::UserEditGuard clicked;
            EXPECT_THROW(doc()->addObject("App::FeatureTest", "clicked"), Base::AbortException);
        }
    }
    app.closeActiveTransaction();
    doc()->setStatus(App::Document::LiveImport, false);

    EXPECT_NE(doc()->getObject("first"), nullptr);
    EXPECT_NE(doc()->getObject("second"), nullptr);
    EXPECT_EQ(doc()->getAvailableUndoNames(), std::vector<std::string> {"Import"});
}

// ... where one that is refused with no import around it leaves nothing (308)
TEST_F(DocumentTest, userEditRefusedTakesItsOwnStepBack)
{
    auto& app = App::GetApplication();
    auto obj = doc()->addObject("App::FeatureTest", "obj");
    doc()->setUndoMode(1);
    doc()->clearUndos();
    app.setActiveTransaction("Edit");
    {
        App::Document::UserEditGuard command;
        ASSERT_NE(doc()->addObject("App::FeatureTest", "before"), nullptr);
        doc()->setStatus(App::Document::LiveImport, true);
        EXPECT_THROW(obj->Label.setValue("refused"), Base::AbortException);
        doc()->setStatus(App::Document::LiveImport, false);
    }
    app.closeActiveTransaction();

    EXPECT_EQ(doc()->getObject("before"), nullptr);
    EXPECT_TRUE(doc()->getAvailableUndoNames().empty());
}

// Suspended by a script inside a command and given back after it or inside
// another one, or in a thread of the script's own
TEST_F(DocumentTest, userEditSuspendGivesBackWhatStandsThen)
{
    std::unique_ptr<App::Document::UserEditSuspend> loading;
    {
        App::Document::UserEditGuard command;
        loading = std::make_unique<App::Document::UserEditSuspend>();
        EXPECT_FALSE(App::Document::isUserEditing());
    }
    loading.reset();
    EXPECT_FALSE(App::Document::isUserEditing());

    loading = std::make_unique<App::Document::UserEditSuspend>();
    {
        App::Document::UserEditGuard other;
        loading.reset();
        EXPECT_TRUE(App::Document::isUserEditing());
    }
    EXPECT_FALSE(App::Document::isUserEditing());

    {
        App::Document::UserEditGuard command;
        std::thread([] {
            App::Document::UserEditSuspend inThread;
            EXPECT_FALSE(App::Document::isUserEditing());
        }).join();
        EXPECT_TRUE(App::Document::isUserEditing());
    }
    EXPECT_FALSE(App::Document::isUserEditing());
}


// A cross-document link made while a document has no file gets its DocInfo
// only at Save(), so nothing watched the linked document for it: closing
// that document left the link holding the deleted object, and the next read
// crashed.  Both the linked document saved and not, the consumer never saved.
TEST_F(DocumentTest, xlinkOfAnUnsavedDocumentDetachesWhenTheTargetCloses)
{
    for (bool saveTarget : {true, false}) {
        auto& app = App::GetApplication();
        const std::string targetName = app.getUniqueDocumentName("xlinkTarget");
        App::Document* target = app.newDocument(targetName.c_str(), "testUser");
        App::DocumentObject* linked = target->addObject("App::FeaturePython", "Linked");
        ASSERT_NE(linked, nullptr);
        std::string path;
        if (saveTarget) {
            path = Base::FileInfo::getTempPath() + targetName + ".TStd";
            target->saveAs(path.c_str());
        }

        App::DocumentObject* owner = doc()->addObject("App::FeaturePython", "Owner");
        auto link = dynamic_cast<App::PropertyXLink*>(
            owner->addDynamicProperty("App::PropertyXLink", "Link"));
        ASSERT_NE(link, nullptr);
        link->setValue(linked);
        ASSERT_EQ(link->getValue(), linked);

        app.closeDocument(targetName.c_str());
        EXPECT_EQ(link->getValue(), nullptr) << "saveTarget " << saveTarget;
        EXPECT_STREQ(link->getObjectName(), "Linked");
        if (!path.empty()) {
            Base::FileInfo(path).deleteFile();
        }
        doc()->removeObject(owner->getNameInDocument());
    }
}

// The same link, its object deleted and the document left open: only a link
// with a file was told, and one without kept the freed object (register 1166).
TEST_F(DocumentTest, xlinkOfAnUnsavedDocumentLetsGoOfADeletedObject)
{
    for (bool undo : {true, false}) {
        auto& app = App::GetApplication();
        const std::string targetName = app.getUniqueDocumentName("xlinkTarget");
        App::Document* target = app.newDocument(targetName.c_str(), "testUser");
        target->setUndoMode(undo ? 1 : 0);
        App::DocumentObject* linked = target->addObject("App::FeaturePython", "Linked");
        ASSERT_NE(linked, nullptr);
        App::DocumentObject* owner = doc()->addObject("App::FeaturePython", "Owner");
        auto link = dynamic_cast<App::PropertyXLink*>(
            owner->addDynamicProperty("App::PropertyXLink", "Link"));
        auto list = dynamic_cast<App::PropertyXLinkSubList*>(
            owner->addDynamicProperty("App::PropertyXLinkSubList", "List"));
        ASSERT_NE(link, nullptr);
        ASSERT_NE(list, nullptr);
        link->setValue(linked);
        list->setValues({linked}, std::vector<std::string> {"Vertex1"});
        ASSERT_EQ(link->getValue(), linked);
        ASSERT_EQ(list->getSize(), 1);

        target->removeObject("Linked");
        EXPECT_EQ(link->getValue(), nullptr) << "undo " << undo;
        std::vector<App::DocumentObject*> links;
        list->getLinks(links);
        EXPECT_TRUE(links.empty()) << "undo " << undo;

        app.closeDocument(targetName.c_str());
        doc()->removeObject(owner->getNameInDocument());
    }
}

namespace
{
int backupsTakenFirst = 0;
/// What a second process saving the same name in the same folder does: it
/// prunes the backup this save listed, before this save gets to it
void takeTheBackupFirst(const std::string& path)
{
    if (path.size() > 5 && path.compare(path.size() - 5, 5, ".TBak") == 0) {
        std::error_code ec;
        if (std::filesystem::remove(std::filesystem::u8path(path), ec)) {
            ++backupsTakenFirst;
        }
    }
}
int backupsIn(const std::string& dir)
{
    int n = 0;
    std::error_code ec;
    for (const auto& entry : std::filesystem::directory_iterator(std::filesystem::u8path(dir), ec)) {
        n += entry.path().extension() == ".TBak" ? 1 : 0;
    }
    return n;
}
}  // namespace

// A save prunes the file's old backups before it keeps the old file as the
// new one. When another process saving the same name in the same folder
// pruned a listed backup first, the delete found nothing to delete -- and the
// save, complete, threw "Save complete, but error while managing backup
// history" (TransactionLogTest beside itself in one temporary folder, the
// mini, 2026-11-30). A backup that is gone is what the pruning wanted.
TEST_F(DocumentTest, aBackupPrunedByAnotherSaveFirstIsNotAnError)
{
    const bool create = App::DocumentParams::getCreateBackupFiles();
    const long count = App::DocumentParams::getCountBackupFiles();
    const bool fcbak = App::DocumentParams::getUseFCBakExtension();
    App::DocumentParams::setCreateBackupFiles(true);
    App::DocumentParams::setCountBackupFiles(1);
    App::DocumentParams::setUseFCBakExtension(true);
    // a folder of this process's own: the cases run side by side (ctest -j)
#ifdef _WIN32
    const int pid = _getpid();
#else
    const int pid = getpid();
#endif
    const std::string dir =
        Base::FileInfo::getTempPath() + "docsave-race-" + std::to_string(pid) + "/";
    std::error_code ec;
    std::filesystem::create_directories(std::filesystem::u8path(dir), ec);
    ASSERT_FALSE(ec) << dir;
    const std::string path = dir + "race.TStd";

    doc()->addObject("App::FeatureTest", "Obj");
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(doc()->save());  // the first file is kept as a backup
    EXPECT_EQ(backupsIn(dir), 1);

    // The control: a save that prunes its backup itself
    EXPECT_NO_THROW(EXPECT_TRUE(doc()->save()));
    EXPECT_EQ(backupsIn(dir), 1);

    // The race: the listed backup gone before the pruning's delete
    backupsTakenFirst = 0;
    App::setBackupRemoveHookForTest(&takeTheBackupFirst);
    try {
        EXPECT_TRUE(doc()->save());
    }
    catch (const Base::Exception& e) {
        ADD_FAILURE() << "a complete save reported: " << e.what();
    }
    App::setBackupRemoveHookForTest(nullptr);
    EXPECT_EQ(backupsTakenFirst, 1);
    EXPECT_TRUE(Base::FileInfo(path).exists());
    EXPECT_EQ(backupsIn(dir), 1) << "the old file kept as the new backup";

    std::filesystem::remove_all(std::filesystem::u8path(dir), ec);
    App::DocumentParams::setCreateBackupFiles(create);
    App::DocumentParams::setCountBackupFiles(count);
    App::DocumentParams::setUseFCBakExtension(fcbak);
}

#ifdef _WIN32
namespace
{
HANDLE heldBackup = INVALID_HANDLE_VALUE;
std::string heldBackupPath;
/// Another program holding the listed backup open without delete sharing (a
/// viewer, a virus scanner): the delete fails and the file stays
void holdTheBackup(const std::string& path)
{
    if (heldBackup == INVALID_HANDLE_VALUE && path.size() > 5
        && path.compare(path.size() - 5, 5, ".TBak") == 0) {
        heldBackup = CreateFileW(std::filesystem::u8path(path).c_str(),
                                 GENERIC_READ,
                                 FILE_SHARE_READ | FILE_SHARE_WRITE,
                                 nullptr,
                                 OPEN_EXISTING,
                                 FILE_ATTRIBUTE_NORMAL,
                                 nullptr);
        if (heldBackup != INVALID_HANDLE_VALUE) {
            heldBackupPath = path;
        }
    }
}
}  // namespace

// The other side of the rule above: a listed backup that cannot be removed
// and is still there is an error, and the message names it. On Windows a file
// another program holds open without FILE_SHARE_DELETE is one such.
TEST_F(DocumentTest, aBackupHeldOpenByAnotherProgramIsStillAnError)
{
    const bool create = App::DocumentParams::getCreateBackupFiles();
    const long count = App::DocumentParams::getCountBackupFiles();
    const bool fcbak = App::DocumentParams::getUseFCBakExtension();
    App::DocumentParams::setCreateBackupFiles(true);
    App::DocumentParams::setCountBackupFiles(1);
    App::DocumentParams::setUseFCBakExtension(true);
    const std::string dir = Base::FileInfo::getTempPath() + "docsave-held-"
        + std::to_string(_getpid()) + "/";
    std::error_code ec;
    std::filesystem::create_directories(std::filesystem::u8path(dir), ec);
    ASSERT_FALSE(ec) << dir;
    const std::string path = dir + "held.TStd";

    doc()->addObject("App::FeatureTest", "Obj");
    ASSERT_TRUE(doc()->saveAs(path.c_str()));
    ASSERT_TRUE(doc()->save());  // the first file is kept as a backup
    EXPECT_EQ(backupsIn(dir), 1);

    heldBackup = INVALID_HANDLE_VALUE;
    heldBackupPath.clear();
    App::setBackupRemoveHookForTest(&holdTheBackup);
    std::string what;
    try {
        doc()->save();
    }
    catch (const Base::Exception& e) {
        what = e.what();
    }
    App::setBackupRemoveHookForTest(nullptr);
    ASSERT_NE(heldBackup, INVALID_HANDLE_VALUE) << "no backup was listed for removal";
    CloseHandle(heldBackup);
    heldBackup = INVALID_HANDLE_VALUE;

    EXPECT_THAT(what, testing::HasSubstr("error while managing backup history"));
    const std::string name = std::filesystem::u8path(heldBackupPath).filename().string();
    EXPECT_THAT(what, testing::HasSubstr(name)) << "the message names the file that stayed";
    EXPECT_TRUE(Base::FileInfo(heldBackupPath).exists());
    EXPECT_TRUE(Base::FileInfo(path).exists()) << "the save itself completed";

    std::filesystem::remove_all(std::filesystem::u8path(dir), ec);
    App::DocumentParams::setCreateBackupFiles(create);
    App::DocumentParams::setCountBackupFiles(count);
    App::DocumentParams::setUseFCBakExtension(fcbak);
}
#endif

TEST_F(DocumentTest, aDocumentReadAgainInPlaceEndsAsAnOpen)
{
    // File > Revert reads the document again in place (Document::restore());
    // Application::restoreDocument() brackets it as an open, so what hangs on
    // the end of an open -- the migration question above all (report 289) --
    // reaches it once. Inside an open it only reads: the open's end is said
    // once
    auto& app = App::GetApplication();
#ifdef _WIN32
    const auto pid = std::to_string(_getpid());
#else
    const auto pid = std::to_string(getpid());
#endif
    const std::string dir = Base::FileInfo::getTempPath() + "revert-ends-as-open-" + pid + "/";
    ASSERT_TRUE(Base::FileInfo(dir).createDirectories());
    const std::string path = dir + "a.TStd";
    doc()->addObject("App::FeatureTest", "Thing");
    ASSERT_TRUE(doc()->saveAs(path.c_str()));

    int started = 0;
    int finished = 0;
    bool restoringAtEnd = true;
    fastsignals::scoped_connection onStart = app.signalStartOpenDocument.connect([&]() {
        ++started;
    });
    fastsignals::scoped_connection onFinish = app.signalFinishOpenDocument.connect([&]() {
        ++finished;
        restoringAtEnd = app.isRestoring();
    });

    // Read again in place: started and finished once, and no longer
    // restoring when the end is said
    app.restoreDocument(*doc());
    EXPECT_EQ(started, 1);
    EXPECT_EQ(finished, 1);
    EXPECT_FALSE(restoringAtEnd);
    EXPECT_NE(doc()->getObject("Thing"), nullptr);

    // Nested inside an open of another file: the open's end only
    auto other = app.newDocument("revertNestedOther", "testUser");
    const std::string otherPath = dir + "b.TStd";
    ASSERT_TRUE(other->saveAs(otherPath.c_str()));
    const std::string otherName = other->getName();
    app.closeDocument(otherName.c_str());
    bool nested = false;
    int finishedInside = -1;
    fastsignals::scoped_connection inside = app.signalStartOpenDocument.connect([&]() {
        if (nested) {
            return;
        }
        nested = true;
        app.restoreDocument(*doc());
        finishedInside = finished;
    });
    started = finished = 0;
    App::Document* opened = app.openDocument(otherPath.c_str());
    ASSERT_NE(opened, nullptr);
    EXPECT_TRUE(nested);
    EXPECT_EQ(finishedInside, 0);
    EXPECT_EQ(started, 1);
    EXPECT_EQ(finished, 1);
    app.closeDocument(opened->getName());
    inside.disconnect();
    onStart.disconnect();
    onFinish.disconnect();
    Base::FileInfo(dir).deleteDirectoryRecursive();
}

// A document closed by an event that runs while files are being opened -- a
// script's timer under the progress bar -- was made the active one and given to
// the caller once it was gone (register 1270)
TEST_F(DocumentTest, aDocumentClosedUnderTheOpenKeepsItsPlaceEmpty)
{
    auto& app = App::GetApplication();
#ifdef _WIN32
    const auto pid = std::to_string(_getpid());
#else
    const auto pid = std::to_string(getpid());
#endif
    const std::string dir = Base::FileInfo::getTempPath() + "closed-under-open-" + pid + "/";
    ASSERT_TRUE(Base::FileInfo(dir).createDirectories());
    std::vector<std::string> files;
    std::vector<std::string> names;
    for (const char* name : {"One", "Two", "Three"}) {
        auto made = app.newDocument(name, name);
        made->addObject("App::FeatureTest", name);
        files.push_back(dir + name + ".TStd");
        ASSERT_TRUE(made->saveAs(files.back().c_str()));
        names.emplace_back(made->getName());
        app.closeDocument(names.back().c_str());
    }

    // Each of the three in turn closed as one of them is finished
    for (std::size_t gone = 0; gone < files.size(); ++gone) {
        std::string closed;
        fastsignals::scoped_connection each = app.signalFinishRestoreDocument.connect(
            [&](const App::Document& finished) {
                // not the one that is finishing: the event comes after it
                if (!closed.empty()) {
                    return;
                }
                for (auto doc : app.getDocuments()) {
                    if (doc != &finished
                        && doc->FileName.getStrValue().find(names[gone] + ".TStd")
                            != std::string::npos) {
                        closed = doc->getName();
                    }
                }
                if (!closed.empty()) {
                    app.closeDocument(closed.c_str());
                }
            });
        std::vector<std::string> errs;
        const auto docs = app.openDocuments(files, nullptr, nullptr, &errs);
        each.disconnect();
        ASSERT_EQ(docs.size(), files.size());
        ASSERT_EQ(errs.size(), files.size());
        ASSERT_FALSE(closed.empty()) << "the instrument: one was closed under it";
        for (std::size_t i = 0; i < files.size(); ++i) {
            if (i == gone) {
                EXPECT_EQ(docs[i], nullptr) << names[gone] << " was closed";
                EXPECT_FALSE(errs[i].empty()) << "and that is said";
                continue;
            }
            ASSERT_NE(docs[i], nullptr) << names[i] << " with " << names[gone] << " closed";
            EXPECT_TRUE(errs[i].empty()) << errs[i];
            EXPECT_NE(docs[i]->getObject(names[i].c_str()), nullptr) << "in its own place";
        }
        const auto open = app.getDocuments();
        auto active = app.getActiveDocument();
        EXPECT_NE(std::find(open.begin(), open.end(), active), open.end())
            << "the active document is an open one";
        for (auto doc : docs) {
            if (doc) {
                app.closeDocument(doc->getName());
            }
        }
    }
    Base::FileInfo(dir).deleteDirectoryRecursive();
}

// A linked file that the same call opens, closed under it: the document that
// links it comes back all the same
TEST_F(DocumentTest, aLinkedFileClosedUnderTheOpenIsLetGoOf)
{
    auto& app = App::GetApplication();
#ifdef _WIN32
    const auto pid = std::to_string(_getpid());
#else
    const auto pid = std::to_string(getpid());
#endif
    const std::string dir = Base::FileInfo::getTempPath() + "linked-closed-" + pid + "/";
    ASSERT_TRUE(Base::FileInfo(dir).createDirectories());
    auto part = app.newDocument("LinkedPart", "LinkedPart");
    auto thing = part->addObject("App::FeatureTest", "Thing");
    ASSERT_TRUE(part->saveAs((dir + "part.TStd").c_str()));
    auto top = app.newDocument("LinkingTop", "LinkingTop");
    ASSERT_TRUE(top->saveAs((dir + "top.TStd").c_str()));
    auto link = dynamic_cast<App::Link*>(top->addObject("App::Link", "Link"));
    ASSERT_NE(link, nullptr);
    link->LinkedObject.setValue(thing);
    ASSERT_TRUE(top->save());
    const std::string topName = top->getName();
    const std::string partName = part->getName();
    app.closeDocument(topName.c_str());
    app.closeDocument(partName.c_str());

    bool closed = false;
    // The part is restored before the document that links it: closed at the
    // first word that a document's links are brought together again
    fastsignals::scoped_connection each = app.signalFinishRestoreDocument.connect(
        [&](const App::Document& finished) {
            for (auto doc : app.getDocuments()) {
                if (!closed && doc != &finished
                    && doc->FileName.getStrValue().find("part.TStd") != std::string::npos) {
                    closed = true;
                    app.closeDocument(doc->getName());
                }
            }
        });
    auto opened = app.openDocument((dir + "top.TStd").c_str());
    each.disconnect();
    EXPECT_TRUE(closed) << "the instrument: the linked one was closed under it";
    ASSERT_NE(opened, nullptr);
    EXPECT_EQ(app.getActiveDocument(), opened);
    EXPECT_NE(opened->getObject("Link"), nullptr);
    app.closeDocument(opened->getName());
    Base::FileInfo(dir).deleteDirectoryRecursive();
}

// The name decides the format for a caller in C++ as well (register 1220):
// FreeCAD opens nothing but the standard format under the name .FCStd
TEST_F(DocumentTest, theNameOfAFileDecidesItsFormat)
{
    const std::string dir = Base::FileInfo::getTempFileName("format");
    Base::FileInfo(dir).deleteFile();
    ASSERT_TRUE(Base::FileInfo(dir).createDirectory());
    auto compact = [](const std::string& path) {
        std::string xml;
        EXPECT_TRUE(App::FileBlobManager::readArchiveMember(path, "Document.xml", xml)) << path;
        return xml.find("<FCDocument ") != std::string::npos;
    };
    ASSERT_GE(doc()->getSaveSchemaVersion(), 5);

    // A copy has the format of its name, and the document keeps its own
    ASSERT_TRUE(doc()->saveCopy((dir + "/copy.FCStd").c_str()));
    EXPECT_FALSE(compact(dir + "/copy.FCStd"));
    EXPECT_GE(doc()->getSaveSchemaVersion(), 5);
    ASSERT_TRUE(doc()->saveCopy((dir + "/copy.TStd").c_str()));
    EXPECT_TRUE(compact(dir + "/copy.TStd"));

    // Saved as, it goes on in the format of its new name
    ASSERT_TRUE(doc()->saveAs((dir + "/doc.FCStd").c_str()));
    EXPECT_FALSE(compact(dir + "/doc.FCStd"));
    EXPECT_EQ(doc()->getSaveSchemaVersion(), 4);
    ASSERT_TRUE(doc()->saveAs((dir + "/doc.TStd").c_str()));
    EXPECT_TRUE(compact(dir + "/doc.TStd"));
    EXPECT_GE(doc()->getSaveSchemaVersion(), 5);

    // Not saved, it has the format it had
    EXPECT_ANY_THROW(doc()->saveAs((dir + "/doc.TStd/no.FCStd").c_str()));
    EXPECT_GE(doc()->getSaveSchemaVersion(), 5);
    Base::FileInfo(dir).deleteDirectoryRecursive();
}

// A save that raises a document into a file beside its own replaces none that is
// there, but by a word for it (register 1261)
TEST_F(DocumentTest, aSaveBesideItsFileReplacesNone)
{
    const std::string dir = Base::FileInfo::getTempFileName("beside");
    Base::FileInfo(dir).deleteFile();
    ASSERT_TRUE(Base::FileInfo(dir).createDirectory());
    const std::string old = dir + "/part.FCStd";
    const std::string there = dir + "/part.TStd";
    ASSERT_TRUE(doc()->saveAs(old.c_str()));
    {
        std::ofstream(there) << "another file";
    }
    doc()->SaveSchemaVersion.setValue(5);
    EXPECT_ANY_THROW(doc()->save());
    EXPECT_EQ(doc()->FileName.getStrValue(), old);
    EXPECT_EQ(std::filesystem::file_size(there), 12U);
    Base::FileInfo(dir).deleteDirectoryRecursive();
}

// NOLINTEND(readability-magic-numbers)
