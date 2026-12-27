// SPDX-License-Identifier: LGPL-2.1-or-later

// The transaction log and the shape property (docs/TransactionLogJournal.md sec
// 20.2, decision 6b): a shape that keeps the file it was last saved to
// answers the log with that file's hash instead of exporting again.

#include "gtest/gtest.h"

#include <algorithm>
#include <filesystem>
#include <functional>
#include <future>
#include <sstream>

#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRep_Builder.hxx>
#include <GProp_GProps.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentParams.h>
#include <App/FileBlobManager.h>
#include <App/PropertyAppearance.h>
#include <App/PropertyFile.h>
#include <App/TransactionLog.h>
#include <App/TransactionValue.h>
#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>
#include <Mod/Part/App/FeatureCompound.h>
#include <Mod/Part/App/FeatureFillet.h>
#include <Mod/Part/App/FeaturePartBox.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/App/PartParams.h>
#include <Mod/Part/App/PrimitiveFeature.h>
#include <src/App/InitApplication.h>

namespace {

class TransactionLogShapeTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _mode = App::DocumentParams::getTransactionLog();
        App::DocumentParams::setTransactionLog(1);
        _docName = App::GetApplication().getUniqueDocumentName("txnshape");
        _doc = App::GetApplication().newDocument(_docName.c_str(), "testUser");
        _doc->setUndoMode(1);
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_docName.c_str());
        App::DocumentParams::setTransactionLog(_mode);
    }

    /// The op of `seq` on Shape of `obj`, or null.
    static const App::LogOp* shapeOp(std::vector<App::LogOp>& ops, long cid)
    {
        for (auto& o : ops) {
            if (o.cid == cid && o.prop == "Shape" && o.op == "set")
                return &o;
        }
        return nullptr;
    }

    long _mode {0};
    std::string _docName;
    App::Document* _doc {};
};

TEST_F(TransactionLogShapeTest, savedShapeAnswersWithItsBlob)
{
    _doc->openTransaction("box");
    auto box = static_cast<Part::Box*>(_doc->addObject("Part::Box", "Box"));
    _doc->commitTransaction();
    _doc->recompute();

    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);

    // Not saved yet: the first edit's before value has to carry the geometry.
    _doc->openTransaction("edit 1");
    box->Length.setValue(20);
    _doc->commitTransaction();
    _doc->recompute();
    auto& store = log->store();
    auto txns = store.transactions();
    const App::LogOp* op = nullptr;
    for (auto& t : txns) {
        auto ops = store.ops(t.seq);
        if (auto o = shapeOp(ops, box->getID())) {
            if (!o->vbefore.empty())
                op = new App::LogOp(*o);
        }
    }
    ASSERT_TRUE(op);
    App::CapturedValue exported;
    ASSERT_TRUE(log->readValue(op->vbefore, exported));
    EXPECT_EQ(exported.fragment.find("hash="), std::string::npos) << exported.fragment;
    EXPECT_EQ(exported.attachments.size(), 1u);
    delete op;

    // Saved: the shape holds its blob, and the next edit's before value is
    // the fragment naming it, with nothing attached.
    const std::string path = Base::FileInfo::getTempPath() + "txnshape.FCStd";
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    ASSERT_TRUE(box->Shape.getBlob());
    const std::string blobHash = box->Shape.getBlob()->hash();

    _doc->openTransaction("edit 2");
    box->Length.setValue(30);
    _doc->commitTransaction();
    _doc->recompute();
    // The shape is written twice per edit -- once as the feature reacts
    // to Length, once by the recompute -- and the first write's copy is
    // the one that still holds the saved file.
    txns = store.transactions();
    size_t referencing = 0, exporting = 0;
    for (auto& t : txns) {
        auto ops = store.ops(t.seq);
        auto o = shapeOp(ops, box->getID());
        if (!o || o->vbefore.empty())
            continue;
        App::CapturedValue v;
        ASSERT_TRUE(log->readValue(o->vbefore, v));
        if (v.fragment.find("hash=\"" + blobHash + "\"") != std::string::npos) {
            ++referencing;
            EXPECT_TRUE(v.attachments.empty());
            // The names of its elements are in the fragment, a box's
            // twenty-six (Part::PrimitiveNames); its geometry is not
            EXPECT_LT(v.fragment.size(), 2048u);
        }
        else {
            ++exporting;
            EXPECT_EQ(v.attachments.size(), 1u);
        }
    }
    EXPECT_EQ(referencing, 1u);
    EXPECT_GE(exporting, 2u);

    // The live shape has changed since: it answers with no blob, and the
    // log still holds the file the value named.
    EXPECT_FALSE(box->Shape.contentBlob());
    EXPECT_TRUE(Base::FileInfo(_doc->getFileBlobManager().find(blobHash)
                                   ? _doc->getFileBlobManager().find(blobHash)->path()
                                   : std::string()).exists());

    Base::FileInfo(path).deleteFile();
}

// Sec 23.16: a shape's part in a composed snapshot is what a save writes --
// the file the snapshot's own pass made -- never the value the log took from
// a detached copy, which names no file (or another one) and no hasher.
TEST_F(TransactionLogShapeTest, composedSnapshotChecksOutAChangedShape)
{
    _doc->openTransaction("box");
    auto box = static_cast<Part::Box*>(_doc->addObject("Part::Box", "Box"));
    _doc->commitTransaction();
    _doc->recompute();
    const std::string path = Base::FileInfo::getTempPath() + "txnshape-composed.FCStd";
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    for (double length : {20.0, 30.0}) {
        _doc->openTransaction("length");
        box->Length.setValue(length);
        _doc->commitTransaction();
        _doc->recompute();
        ASSERT_GT(_doc->snapshotToLog(), 0);
    }
    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);
    auto& store = log->store();
    ASSERT_EQ(store.versions().size(), 3u);

    // The box's file, by the name the archive gives it, in every version;
    // each older one a patch toward the next -- a length edit moves a few
    // numbers -- and the newest the file the log holds.
    std::vector<std::string> files;
    for (int64_t num = 1; num <= 3; ++num) {
        for (const auto& e : store.manifest(num)) {
            if (e.entry == "Box.Shape.brp")
                files.push_back(e.hash);
        }
    }
    ASSERT_EQ(files.size(), 3u);
    for (size_t i = 0; i < files.size(); ++i) {
        App::LogEntity e;
        ASSERT_TRUE(store.getEntity(files[i], e));
        EXPECT_EQ(e.kind, "blob");
        if (i + 1 < files.size()) {
            EXPECT_EQ(e.enc, "delta") << i;
            EXPECT_EQ(e.base, files[i + 1]) << i;
            EXPECT_FALSE(log->heldBlob(files[i])) << i;
        }
        else {
            EXPECT_EQ(e.enc, "file");
            EXPECT_TRUE(log->heldBlob(files[i]));
        }
    }

    for (auto [num, volume] : {std::pair<int64_t, double> {2, 2000.0}, {1, 1000.0}, {3, 3000.0}}) {
        ASSERT_TRUE(_doc->restoreVersion(num));
        auto restored = static_cast<Part::Box*>(_doc->getObject("Box"));
        ASSERT_TRUE(restored);
        ASSERT_FALSE(restored->Shape.getShape().isNull()) << num;
        GProp_GProps props;
        BRepGProp::VolumeProperties(restored->Shape.getShape().getShape(), props);
        EXPECT_NEAR(props.Mass(), volume, 1e-6) << num;
    }
    Base::FileInfo(path).deleteFile();
}

// Sec 23.16: a value that names a file names what that file borrows too, so
// the log holds the lenders' files with it.
TEST_F(TransactionLogShapeTest, borrowedFilesAreHeld)
{
    _doc->openTransaction("parts");
    auto box = static_cast<Part::Box*>(_doc->addObject("Part::Box", "Box"));
    auto cyl = static_cast<Part::Cylinder*>(_doc->addObject("Part::Cylinder", "Cylinder"));
    auto compound = static_cast<Part::Compound*>(_doc->addObject("Part::Compound", "Compound"));
    compound->Links.setValues({box, cyl});
    _doc->commitTransaction();
    _doc->recompute();
    const std::string path = Base::FileInfo::getTempPath() + "txnshape-borrow.FCStd";
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    const App::FileBlobHandle held = compound->Shape.getBlob();
    ASSERT_TRUE(held);
    const std::vector<std::string> sources = held->sources();
    ASSERT_EQ(sources.size(), 2u) << "the compound's file borrows its two parts";

    // The compound changes; its before value names the saved file.
    _doc->openTransaction("length");
    box->Length.setValue(20);
    _doc->commitTransaction();
    _doc->recompute();
    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);
    auto& store = log->store();
    App::LogEntity e;
    ASSERT_TRUE(store.getEntity(held->hash(), e));
    EXPECT_EQ(e.kind, "blob");
    std::vector<std::string> reads;
    for (const auto& r : e.refs) {
        if (r.role == "blob")
            reads.push_back(r.target);
    }
    std::sort(reads.begin(), reads.end());
    std::vector<std::string> expected = sources;
    std::sort(expected.begin(), expected.end());
    EXPECT_EQ(reads, expected);
    for (const auto& hash : sources) {
        App::LogEntity source;
        ASSERT_TRUE(store.getEntity(hash, source)) << hash;
        EXPECT_EQ(source.kind, "blob");
    }
    Base::FileInfo(path).deleteFile();
}

}  // namespace

namespace {

double volumeOf(const Part::Box* box)
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(box->Shape.getShape().getShape(), props);
    return props.Mass();
}

// docs/TransactionLogJournal.md sec 25: a crashed session with shapes -- values the
// log keeps as blobs in the pack store -- comes back with its shapes, and
// the version it replays over is a saved file's.
TEST_F(TransactionLogShapeTest, recoversShapesFromTheLeftoverStore)
{
    _doc->openTransaction("box");
    auto box = static_cast<Part::Box*>(_doc->addObject("Part::Box", "Box"));
    _doc->commitTransaction();
    _doc->recompute();
    const std::string path = Base::FileInfo::getTempPath() + "txnshape-recover.FCStd";
    ASSERT_TRUE(_doc->saveAs(path.c_str()));   // the anchor

    _doc->openTransaction("length");
    box->Length.setValue(25);
    _doc->commitTransaction();
    _doc->recompute();
    auto cyl = static_cast<Part::Cylinder*>(_doc->addObject("Part::Cylinder", "Cylinder"));
    cyl->Radius.setValue(3);
    _doc->recompute();
    // Edited and never recomputed: touched at the crash, and after.
    _doc->openTransaction("height");
    box->Height.setValue(7);
    _doc->commitTransaction();
    ASSERT_TRUE(box->isTouched());
    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);
    log->flush();
    _doc->getFileBlobManager().flush();

    const std::string crashed = Base::FileInfo::getTempPath() + "txnshape-crashed";
    Base::FileInfo(crashed).deleteDirectoryRecursive();
    for (const char* sub : {"history", "blobs"}) {
        const std::string from = _doc->TransientDir.getStrValue() + "/" + sub;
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
    EXPECT_STREQ(recovered->FileName.getValue(), _doc->FileName.getValue());
    auto rbox = dynamic_cast<Part::Box*>(recovered->getObject("Box"));
    auto rcyl = dynamic_cast<Part::Cylinder*>(recovered->getObject("Cylinder"));
    ASSERT_TRUE(rbox);
    ASSERT_TRUE(rcyl);
    EXPECT_DOUBLE_EQ(rbox->Length.getValue(), 25.0);
    EXPECT_DOUBLE_EQ(rbox->Height.getValue(), 7.0);
    EXPECT_DOUBLE_EQ(rcyl->Radius.getValue(), 3.0);
    auto volume = [](const TopoDS_Shape& shape) {
        GProp_GProps props;
        BRepGProp::VolumeProperties(shape, props);
        return props.Mass();
    };
    ASSERT_FALSE(rbox->Shape.getShape().isNull());
    ASSERT_FALSE(rcyl->Shape.getShape().isNull());
    EXPECT_NEAR(volume(rbox->Shape.getShape().getShape()),
                volume(box->Shape.getShape().getShape()), 1e-6);
    EXPECT_NEAR(volume(rcyl->Shape.getShape().getShape()),
                volume(cyl->Shape.getShape().getShape()), 1e-6);
    // The shapes are the log's, not recomputed, and the touched state is
    // the session's: the cylinder was recomputed, the box edited since.
    EXPECT_FALSE(rcyl->isTouched());
    EXPECT_TRUE(rbox->isTouched());
    App::GetApplication().closeDocument(name.c_str());
    Base::FileInfo(path).deleteFile();
}

}  // namespace

// Sec 24.3: a cold undo restores a shape whose file the log keeps only as a
// delta -- the file is decoded back into the document's store, and the
// shape comes back without a recompute.
TEST_F(TransactionLogShapeTest, coldUndoReadoptsADeltaBlob)
{
    _doc->openTransaction("box");
    auto box = static_cast<Part::Box*>(_doc->addObject("Part::Box", "Box"));
    _doc->recompute();
    _doc->commitTransaction();
    const std::string path = Base::FileInfo::getTempPath() + "txnshape-cold.FCStd";
    ASSERT_TRUE(_doc->saveAs(path.c_str()));
    ASSERT_TRUE(box->Shape.getBlob());
    const std::string saved = box->Shape.getBlob()->hash();

    _doc->setMaxUndoStackSize(1);
    for (double length : {20.0, 30.0}) {
        _doc->openTransaction("length");
        box->Length.setValue(length);
        _doc->recompute();   // the outputs are part of the step
        _doc->commitTransaction();
        ASSERT_GT(_doc->snapshotToLog(), 0);
    }
    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);
    auto& store = log->store();
    App::LogEntity e;
    ASSERT_TRUE(store.getEntity(saved, e));
    EXPECT_EQ(e.enc, "delta");
    EXPECT_FALSE(_doc->getFileBlobManager().find(saved)) << "nothing holds the file any more";

    ASSERT_TRUE(_doc->undo());   // hot
    EXPECT_NEAR(volumeOf(box), 2000.0, 1e-6);
    const bool touchedHot = box->isTouched();
    ASSERT_TRUE(_doc->undo());   // cold: from the log
    EXPECT_DOUBLE_EQ(box->Length.getValue(), 10.0);
    EXPECT_EQ(box->isTouched(), touchedHot);
    EXPECT_NEAR(volumeOf(box), 1000.0, 1e-6);
    ASSERT_TRUE(_doc->getFileBlobManager().find(saved));
    EXPECT_TRUE(log->heldBlob(saved));
    ASSERT_TRUE(store.getEntity(saved, e));
    EXPECT_EQ(e.enc, "file");

    ASSERT_TRUE(_doc->redo());
    ASSERT_TRUE(_doc->redo());
    EXPECT_NEAR(volumeOf(box), 3000.0, 1e-6);
    Base::FileInfo(path).deleteFile();
}

// Sec 27.99: with the freeze off a shape value shares its TShapes with
// whoever else holds them, and they may be edited in place. Its copy is
// written as the commit takes it, on the main thread -- not by the worker,
// which would read the TShapes while they change (the crash of sec 27.97)
// and log whatever they had become by then.
TEST_F(TransactionLogShapeTest, anUnfrozenShapeIsLoggedAsCommitted)
{
    struct Freeze
    {
        Freeze() { Part::PartParams::setImmutableShapeValues(false); }
        ~Freeze() { Part::PartParams::removeImmutableShapeValues(); }
    } freezeOff;
    _doc->openTransaction("feature");
    auto feat = static_cast<Part::Feature*>(_doc->addObject("Part::Feature", "Feature"));
    _doc->commitTransaction();
    auto log = _doc->getTransactionLog();
    ASSERT_TRUE(log);

    TopoDS_Shape box = BRepPrimAPI_MakeBox(10, 10, 10).Shape();
    // The worker is held until the edit below is done, so a value it
    // wrote itself would have the moved vertex.
    struct Gate
    {
        std::promise<void> open;
        ~Gate()
        {
            try {
                open.set_value();
            }
            catch (const std::future_error&) {
            }
        }
    } gate;
    std::shared_future<void> opened = gate.open.get_future().share();
    App::TransactionLogCore::of(_doc->getFileHistory()).post([opened]() { opened.wait(); });

    _doc->openTransaction("shape");
    feat->Shape.setValue(box);
    _doc->commitTransaction();
    ASSERT_FALSE(feat->Shape.getValue().Immutable());
    EXPECT_FALSE(feat->Shape.canSaveOffThread());
    const App::CapturedValue committed = App::captureValue(*_doc, feat->Shape);
    ASSERT_TRUE(committed.ok);
    ASSERT_EQ(committed.attachments.size(), 1u);

    TopExp_Explorer vertex(box, TopAbs_VERTEX);
    ASSERT_TRUE(vertex.More());
    BRep_Builder().UpdateVertex(TopoDS::Vertex(vertex.Current()), gp_Pnt(100, 100, 100), 1e-7);
    const App::CapturedValue edited = App::captureValue(*_doc, feat->Shape);
    ASSERT_EQ(edited.attachments.size(), 1u);
    ASSERT_NE(edited.attachments[0].bytes, committed.attachments[0].bytes);
    gate.open.set_value();

    auto& store = log->store();   // waits for the worker
    std::string after;
    for (auto& t : store.transactions()) {
        auto ops = store.ops(t.seq);
        if (auto o = shapeOp(ops, feat->getID()))
            after = o->vafter;
    }
    ASSERT_FALSE(after.empty());
    App::CapturedValue logged;
    ASSERT_TRUE(log->readValue(after, logged));
    ASSERT_EQ(logged.attachments.size(), 1u);
    EXPECT_EQ(logged.attachments[0].bytes, committed.attachments[0].bytes);
}

// A null value and a frozen one stay with the worker.
TEST_F(TransactionLogShapeTest, aFrozenShapeIsSavedOffThread)
{
    Part::PropertyPartShape prop;
    EXPECT_TRUE(prop.canSaveOffThread());
    prop.setValue(BRepPrimAPI_MakeBox(10, 10, 10).Shape());
    EXPECT_EQ(prop.canSaveOffThread(), Part::PartParams::getImmutableShapeValues());
}

namespace
{

/* A file a value names is a file whatever else has its bytes (register 1280).
 *
 * The log keeps content once, by its hash. A shape's file may be the bytes of
 * the attachment an earlier value carried the shape in: every shape's in a
 * document that prefers binary, a null shape's and an empty compound's in any.
 * Each case is run with the preference on and off.
 */
class FilesByRole: public ::testing::TestWithParam<bool>
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _mode = App::DocumentParams::getTransactionLog();
        _coalesce = App::DocumentParams::getTransactionLogCoalesceSeconds();
        App::DocumentParams::setTransactionLog(2);  // in the file
        App::DocumentParams::setTransactionLogCoalesceSeconds(0);
        _tmp = Base::FileInfo::getTempFileName("txnfiles") + ".d/";
        Base::FileInfo(_tmp).createDirectories();
        doc = App::GetApplication().newDocument("txnfiles", "testUser");
        doc->PreferBinary.setValue(GetParam());
        doc->setUndoMode(1);
    }

    void TearDown() override
    {
        App::GetApplication().closeAllDocuments();
        App::DocumentParams::setTransactionLog(_mode);
        App::DocumentParams::setTransactionLogCoalesceSeconds(_coalesce);
        std::error_code gone;
        std::filesystem::remove_all(std::filesystem::u8path(_tmp), gone);
        Base::FileInfo(_tmp.substr(0, _tmp.size() - 3)).deleteFile();
    }

    static TopoDS_Shape boxOf(double length)
    {
        return BRepPrimAPI_MakeBox(length, 1.0, 1.0).Shape();
    }

    static TopoDS_Shape emptyCompound()
    {
        TopoDS_Compound compound;
        BRep_Builder().MakeCompound(compound);
        return compound;
    }

    static std::string say(const Part::TopoShape& shape)
    {
        if (shape.isNull())
            return "null";
        GProp_GProps props;
        BRepGProp::VolumeProperties(shape.getShape(), props);
        return shape.shapeName() + " " + std::to_string(std::lround(props.Mass()));
    }

    static Part::PropertyPartShape* shapeOf(App::Document* in, const char* object, const char* prop)
    {
        auto obj = in->getObject(object);
        return obj ? dynamic_cast<Part::PropertyPartShape*>(obj->getPropertyByName(prop)) : nullptr;
    }

    /// The three shapes of the document: one, a compound with nothing in it
    /// at first, and one null at first
    static std::string say(App::Document* in)
    {
        std::string out;
        for (auto [object, prop] : {std::pair<const char*, const char*> {"Given", "Shape"},
                                    {"Empty", "Shape"},
                                    {"Given", "Other"}}) {
            auto shape = shapeOf(in, object, prop);
            out += (out.empty() ? "" : ", ") + (shape ? say(shape->getShape()) : "no property");
        }
        return out;
    }

    void step(const char* name, const std::function<void()>& make)
    {
        doc->openTransaction(name);
        make();
        doc->recompute();
        doc->commitTransaction();
    }

    void create()
    {
        step("create", [this]() {
            auto given = static_cast<Part::Feature*>(doc->addObject("Part::Feature", "Given"));
            given->addDynamicProperty("Part::PropertyPartShape", "Other");
            given->Shape.setValue(boxOf(1));
            auto empty = static_cast<Part::Feature*>(doc->addObject("Part::Feature", "Empty"));
            empty->Shape.setValue(emptyCompound());
        });
    }

    void change(double length)
    {
        step("change", [this, length]() {
            shapeOf(doc, "Given", "Shape")->setValue(boxOf(length));
            shapeOf(doc, "Empty", "Shape")->setValue(boxOf(length + 1));
            shapeOf(doc, "Given", "Other")->setValue(boxOf(length + 2));
        });
    }

    std::string file(const char* name) const
    {
        return _tmp + name + ".FCStd";
    }

    /// The bytes of the first attachment a value of `object`.`prop` carries
    std::string attached(const char* object, const char* prop)
    {
        auto log = doc->getTransactionLog();
        log->flush();
        const long id = doc->getObject(object)->getID();
        for (const auto& t : log->store().transactions()) {
            for (const auto& op : log->store().ops(t.seq)) {
                if (op.cid != id || op.prop != prop)
                    continue;
                for (const auto& hash : {op.vbefore, op.vafter}) {
                    App::CapturedValue value;
                    if (!hash.empty() && log->readValue(hash, value) && !value.attachments.empty())
                        return value.attachments.front().bytes;
                }
            }
        }
        return {};
    }

    /// The session's log and files as a crash would leave them
    std::string crash()
    {
        doc->getTransactionLog()->flush();
        doc->getFileBlobManager().flush();
        const std::string crashed = _tmp + "crashed";
        for (const char* sub : {"history", "blobs"}) {
            const std::string to = crashed + "/" + sub;
            Base::FileInfo(to).createDirectories();
            const std::string from = doc->TransientDir.getStrValue() + "/" + sub;
            if (!Base::FileInfo(from).isDir())
                continue;
            for (const auto& each : Base::FileInfo(from).getDirectoryContent()) {
                if (each.isFile())
                    each.copyTo((to + "/" + each.fileName()).c_str());
            }
        }
        return crashed;
    }

    const std::string asCreated = "Solid 1, Compound 0, null";
    App::Document* doc {};
    std::string _tmp;
    long _mode {0};
    double _coalesce {0};
};

INSTANTIATE_TEST_SUITE_P(PreferBinary, FilesByRole, ::testing::Bool(), [](const auto& info) {
    return info.param ? "On" : "Off";
});

TEST_P(FilesByRole, anOlderVersionOfAReopenedFileHasItsShapes)
{
    create();
    ASSERT_EQ(say(doc), asCreated);
    ASSERT_TRUE(doc->saveAs(file("versions").c_str()));
    change(4);
    ASSERT_TRUE(doc->save());
    change(7);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("versions").c_str(), false);
    ASSERT_TRUE(doc);
    EXPECT_EQ(say(doc), "Solid 7, Solid 8, Solid 9");
    const auto versions = doc->getTransactionLog()->store().versions();
    ASSERT_GE(versions.size(), 2U);
    for (auto [at, was] : {std::pair<size_t, std::string> {0, asCreated},
                           {1, "Solid 4, Solid 5, Solid 6"}}) {
        auto version = doc->openVersion(versions[at].num, false);
        ASSERT_TRUE(version);
        ASSERT_NE(version, doc);
        EXPECT_EQ(say(version), was) << "version " << versions[at].num;
        App::GetApplication().closeDocument(version->getName());
    }
}

TEST_P(FilesByRole, aReopenedFileRestoredToAnOlderVersionHasItsShapes)
{
    create();
    ASSERT_TRUE(doc->saveAs(file("restored").c_str()));
    change(4);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("restored").c_str(), false);
    ASSERT_TRUE(doc);
    ASSERT_EQ(say(doc), "Solid 4, Solid 5, Solid 6");
    ASSERT_TRUE(doc->restoreVersion(doc->getTransactionLog()->store().versions().front().num));
    EXPECT_EQ(say(doc), asCreated);
}

// The same in a file whose log holds a shape's file as the attachment it was
// first stored as, which is how it was written before
TEST_P(FilesByRole, aLogThatHoldsAFileAsAnAttachmentHasItsShapes)
{
    create();
    ASSERT_TRUE(doc->saveAs(file("before").c_str()));
    change(4);
    ASSERT_TRUE(doc->save());
    auto log = doc->getTransactionLog();
    log->flush();
    auto& store = log->store();
    const int64_t first = store.versions().front().num;
    size_t made = 0;
    for (const auto& e : store.manifest(first)) {
        App::LogEntity entity;
        if (e.entry.find(".Shape.") == std::string::npos
                && e.entry.find(".Other.") == std::string::npos)
            continue;
        ASSERT_TRUE(store.getEntity(e.hash, entity)) << e.entry;
        EXPECT_EQ(entity.kind, "blob") << e.entry;
        EXPECT_EQ(entity.tier, "durable") << e.entry;
        App::CapturedValue bytes;
        ASSERT_TRUE(log->readValue(e.hash, bytes)) << e.entry;
        store.reencodeEntity(e.hash, "raw", "", bytes.fragment);
        store.retypeEntity(e.hash, "attach", "durable");
        ++made;
    }
    EXPECT_GE(made, 3U);
    change(7);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("before").c_str(), false);
    ASSERT_TRUE(doc);
    auto version = doc->openVersion(first, false);
    ASSERT_TRUE(version);
    EXPECT_EQ(say(version), asCreated);
    App::GetApplication().closeDocument(version->getName());
    ASSERT_TRUE(doc->restoreVersion(first));
    EXPECT_EQ(say(doc), asCreated);
}

// The step before is no longer in the undo stack, so its values are read from
// the log, and the file they name is no longer live
TEST_P(FilesByRole, anUndoReadFromTheLogHasItsShapes)
{
    create();
    doc->setMaxUndoStackSize(1);
    ASSERT_TRUE(doc->saveAs(file("undo").c_str()));
    for (double length : {4.0, 7.0}) {
        change(length);
        ASSERT_GT(doc->snapshotToLog(), 0);
    }
    ASSERT_TRUE(doc->undo());
    EXPECT_EQ(say(doc), "Solid 4, Solid 5, Solid 6");
    ASSERT_TRUE(doc->undo());
    EXPECT_EQ(say(doc), asCreated);
    ASSERT_TRUE(doc->redo());
    EXPECT_EQ(say(doc), "Solid 4, Solid 5, Solid 6");
    ASSERT_TRUE(doc->redo());
    EXPECT_EQ(say(doc), "Solid 7, Solid 8, Solid 9");
}

TEST_P(FilesByRole, aRecoveredSessionHasItsShapes)
{
    create();
    ASSERT_TRUE(doc->saveAs(file("recovered").c_str()));
    change(4);
    ASSERT_GT(doc->snapshotToLog(), 0);
    ASSERT_TRUE(doc->undo());
    ASSERT_EQ(say(doc), asCreated);
    const std::string crashed = crash();
    auto recovered = App::GetApplication().recoverDocument(crashed.c_str(), false);
    ASSERT_TRUE(recovered);
    EXPECT_EQ(say(recovered), asCreated);
    ASSERT_TRUE(recovered->redo()) << recovered->undoRefusal();
    EXPECT_EQ(say(recovered), "Solid 4, Solid 5, Solid 6");
}

// The same bytes as a file the user put in and as the attachment of a value
// that carries its shape
TEST_P(FilesByRole, anIncludedFileWithTheBytesOfAnAttachmentIsKept)
{
    create();
    const std::string bytes = attached("Given", "Shape");
    ASSERT_FALSE(bytes.empty());
    const std::string source = _tmp + "same.txt";
    {
        Base::ofstream out(Base::FileInfo(source), std::ios::out | std::ios::binary);
        out << bytes;
    }
    auto included = [](App::Document* in) {
        auto obj = in->getObject("Given");
        auto prop = obj ? dynamic_cast<App::PropertyFileIncluded*>(obj->getPropertyByName("File"))
                        : nullptr;
        if (!prop || !*prop->getValue())
            return std::string("nothing");
        std::ostringstream text;
        Base::ifstream from(Base::FileInfo(prop->getValue()), std::ios::in | std::ios::binary);
        text << from.rdbuf();
        return text.str();
    };
    step("include", [&]() {
        auto given = doc->getObject("Given");
        auto prop = given->addDynamicProperty("App::PropertyFileIncluded", "File");
        static_cast<App::PropertyFileIncluded*>(prop)->setValue(source.c_str(), "same.txt");
    });
    ASSERT_TRUE(included(doc) == bytes);
    ASSERT_TRUE(doc->saveAs(file("included").c_str()));
    // The attachment is still what the value that carries it reads
    EXPECT_TRUE(attached("Given", "Shape") == bytes);
    step("other", [&]() {
        {
            Base::ofstream out(Base::FileInfo(source), std::ios::out | std::ios::binary);
            out << "other";
        }
        static_cast<App::PropertyFileIncluded*>(doc->getObject("Given")->getPropertyByName("File"))
            ->setValue(source.c_str(), "same.txt");
    });
    change(4);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("included").c_str(), false);
    ASSERT_TRUE(doc);
    EXPECT_EQ(included(doc), "other");
    auto version =
        doc->openVersion(doc->getTransactionLog()->store().versions().front().num, false);
    ASSERT_TRUE(version);
    EXPECT_TRUE(included(version) == bytes) << included(version).size() << " bytes";
    EXPECT_EQ(say(version), asCreated);
}

// An appearance names its images in its own data, not in an attribute
TEST_P(FilesByRole, anImageWithTheBytesOfAnAttachmentIsKept)
{
    create();
    const std::string bytes = attached("Given", "Shape");
    ASSERT_FALSE(bytes.empty());
    const std::string source = _tmp + "same.png";
    {
        Base::ofstream out(Base::FileInfo(source), std::ios::out | std::ios::binary);
        out << bytes;
    }
    const std::string unique = "no attachment has these bytes";
    const std::string control = _tmp + "unique.png";
    {
        Base::ofstream out(Base::FileInfo(control), std::ios::out | std::ios::binary);
        out << unique;
    }
    auto appearance = [](App::Document* in) {
        return dynamic_cast<App::PropertyAppearanceList*>(
            in->getObject("Given")->getPropertyByName("Look"));
    };
    // What the two images of the second entry are, the control first
    auto images = [&](App::Document* in) {
        auto list = appearance(in);
        std::string out;
        for (auto [slot, want] : {std::pair<int, const std::string*> {App::SurfaceTexture::Normal,
                                                                      &unique},
                                  {App::SurfaceTexture::BaseColor, &bytes}}) {
            const std::string hash = list ? list->getTexture(1).maps[slot] : std::string();
            const std::string path = hash.empty() ? hash : list->getTextureFile(hash);
            std::ostringstream text;
            if (!path.empty()) {
                Base::ifstream from(Base::FileInfo(path), std::ios::in | std::ios::binary);
                text << from.rdbuf();
            }
            out += hash.empty() ? "not named " : text.str() == *want ? "whole " : "lost ";
        }
        return out;
    };
    step("image", [&]() {
        doc->getObject("Given")->addDynamicProperty("App::PropertyAppearanceList", "Look");
        auto list = appearance(doc);
        list->setSize(3);
        App::SurfaceTexture texture;
        texture.maps[App::SurfaceTexture::BaseColor] =
            list->insertTextureFile(source.c_str(), "png");
        texture.maps[App::SurfaceTexture::Normal] =
            list->insertTextureFile(control.c_str(), "png");
        list->setTexture(1, texture);
    });
    ASSERT_TRUE(doc->saveAs(file("image").c_str()));
    ASSERT_EQ(images(doc), "whole whole ");
    step("none", [&]() { appearance(doc)->setTexture(1, App::SurfaceTexture()); });
    change(4);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("image").c_str(), false);
    ASSERT_TRUE(doc);
    auto version =
        doc->openVersion(doc->getTransactionLog()->store().versions().front().num, false);
    ASSERT_TRUE(version);
    EXPECT_EQ(images(version), "whole whole ");
    // Held by the version, not by the document it was opened from
    App::GetApplication().closeDocument(doc->getName());
    ASSERT_TRUE(version->saveCopy(file("image-copy").c_str()));
    App::GetApplication().closeDocument(version->getName());
    doc = App::GetApplication().openDocument(file("image-copy").c_str(), false);
    ASSERT_TRUE(doc);
    EXPECT_EQ(images(doc), "whole whole ");
    EXPECT_EQ(say(doc), asCreated);
}

/// The warnings about files said while it lives
class FilesMissed: public Base::ILogger
{
public:
    FilesMissed()
    {
        Base::Console().AttachObserver(this);
    }
    ~FilesMissed() override
    {
        Base::Console().DetachObserver(this);
    }
    void SendLog(const std::string&, const std::string& msg, Base::LogStyle level,
                 Base::IntendedRecipient, Base::ContentType) override
    {
        if (level == Base::LogStyle::Warning && msg.find("Included file") != std::string::npos)
            said += msg;
    }
    const char* Name() override
    {
        return "TxnShapeFilesMissed";
    }
    std::string said;
};

// Two files whose logs hold the same content: each version reads its own
// file's, and what it read stays when everything else is closed
TEST_P(FilesByRole, aVersionKeepsWhatItReadFromItsOwnFile)
{
    create();
    ASSERT_TRUE(doc->saveAs(file("one").c_str()));
    change(4);
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());
    ASSERT_TRUE(Base::FileInfo(file("one")).copyTo(file("two").c_str()));

    auto& app = App::GetApplication();
    FilesMissed missed;
    App::Document* one = app.openDocument(file("one").c_str(), false);
    App::Document* two = app.openDocument(file("two").c_str(), false);
    ASSERT_TRUE(one && two && one != two);
    auto firstOf = [](App::Document* of) {
        return of->openVersion(of->getTransactionLog()->store().versions().front().num, false);
    };
    auto older = firstOf(one);
    auto other = firstOf(two);
    ASSERT_TRUE(older && other && older != other);
    // One's files are let go before two's version is read any further
    app.closeDocument(older->getName());
    app.closeDocument(one->getName());
    app.closeDocument(two->getName());
    EXPECT_EQ(say(other), asCreated);
    ASSERT_TRUE(other->saveCopy(file("copy").c_str()));
    app.closeDocument(other->getName());

    doc = app.openDocument(file("copy").c_str(), false);
    ASSERT_TRUE(doc);
    EXPECT_EQ(say(doc), asCreated);
    EXPECT_EQ(missed.said, "");
}

// Below schema 5 a document names every file by its entry in the archive. A log
// written by an earlier version of the program has such versions; this one
// writes none, so the file is recorded as found
TEST_P(FilesByRole, aVersionOfAnOlderFormatIsReadAsBefore)
{
    create();
    ASSERT_TRUE(doc->saveAs(file("older").c_str()));
    const std::string folder = _tmp + "older";
    Base::FileInfo(folder).createDirectories();
    const long current = doc->SaveSchemaVersion.getValue();
    doc->SaveSchemaVersion.setValue(4);
    ASSERT_TRUE(doc->saveCopy(folder.c_str(), false));
    doc->SaveSchemaVersion.setValue(current);
    App::TransactionLog::Entries entries;
    for (const auto& each : Base::FileInfo(folder).getDirectoryContent()) {
        if (!each.isFile())
            continue;
        Base::ifstream from(each, std::ios::in | std::ios::binary);
        std::ostringstream text;
        text << from.rdbuf();
        entries.emplace_back(each.fileName(), text.str());
    }
    std::stable_partition(entries.begin(), entries.end(), [](const auto& e) {
        return e.first == "Document.xml";
    });
    ASSERT_GE(entries.size(), 3U) << "the shapes are entries";
    ASSERT_EQ(entries.front().first, "Document.xml");
    ASSERT_NE(entries.front().second.find("SchemaVersion=\"4\""), std::string::npos);

    auto& core = App::TransactionLogCore::of(doc->getFileHistory());
    const int64_t num = core.recordFile(file("older"), entries, {}, 4);
    ASSERT_GT(num, 0);
    core.flush();
    auto version = doc->openVersion(num, false);
    ASSERT_TRUE(version);
    EXPECT_EQ(say(version), asCreated);
}

// A list the save writes as an entry of its own, and a file with its bytes:
// each in its own place
TEST_P(FilesByRole, anEntryAndAFileWithTheSameBytesAreBothRead)
{
    step("fillet", [this]() {
        auto box = static_cast<Part::Box*>(doc->addObject("Part::Box", "Box"));
        auto fillet = static_cast<Part::Fillet*>(doc->addObject("Part::Fillet", "Fillet"));
        fillet->Base.setValue(box);
        doc->recompute();
        std::vector<Part::FilletElement> edges;
        for (int i = 1; i <= 12; ++i)
            edges.emplace_back(i, 0.1 + i / 1000.0, 0.1 + i / 1000.0);
        fillet->Edges.setValues(edges);
    });
    ASSERT_TRUE(doc->saveAs(file("entry").c_str()));
    auto log = doc->getTransactionLog();
    log->flush();
    std::string bytes;
    for (const auto& e : log->store().manifest(log->store().versions().front().num)) {
        App::CapturedValue value;
        if (e.entry.rfind("Fillet.Edges", 0) == 0 && log->readValue(e.hash, value))
            bytes = value.fragment;
    }
    ASSERT_FALSE(bytes.empty());
    const std::string source = _tmp + "edges.txt";
    {
        Base::ofstream out(Base::FileInfo(source), std::ios::out | std::ios::binary);
        out << bytes;
    }
    step("include", [&]() {
        auto prop = doc->getObject("Box")->addDynamicProperty("App::PropertyFileIncluded", "File");
        static_cast<App::PropertyFileIncluded*>(prop)->setValue(source.c_str(), "edges.txt");
    });
    ASSERT_TRUE(doc->save());
    log->flush();
    const int64_t both = log->store().versions().back().num;
    step("change", [this]() {
        static_cast<Part::Fillet*>(doc->getObject("Fillet"))
            ->Edges.setValues({Part::FilletElement(2, 1.5, 1.5)});
        doc->getObject("Box")->removeDynamicProperty("File");
    });
    ASSERT_TRUE(doc->save());
    App::GetApplication().closeDocument(doc->getName());

    doc = App::GetApplication().openDocument(file("entry").c_str(), false);
    ASSERT_TRUE(doc);
    auto version = doc->openVersion(both, false);
    ASSERT_TRUE(version);
    auto fillet = dynamic_cast<Part::Fillet*>(version->getObject("Fillet"));
    ASSERT_TRUE(fillet);
    ASSERT_EQ(fillet->Edges.getSize(), 12);
    EXPECT_DOUBLE_EQ(fillet->Edges.getValues()[11].radius1, 0.112);
    auto prop = dynamic_cast<App::PropertyFileIncluded*>(
        version->getObject("Box")->getPropertyByName("File"));
    ASSERT_TRUE(prop);
    std::ostringstream text;
    Base::ifstream from(Base::FileInfo(prop->getValue()), std::ios::in | std::ios::binary);
    text << from.rdbuf();
    EXPECT_TRUE(text.str() == bytes) << text.str().size() << " bytes";
}

// The same bytes may be stored under an extension that is not the shape's
TEST(ShapeContent, isReadByHowItStarts)
{
    tests::initApplication();  // the export goes by preferences
    const Part::TopoShape box(BRepPrimAPI_MakeBox(1.0, 2.0, 3.0).Shape());
    std::ostringstream binary, text;
    box.exportBinary(binary, true);
    box.exportBrep(text);
    const auto isBinary = &Part::PropertyPartShape::isBinaryContent;
    for (bool extension : {false, true}) {
        EXPECT_TRUE(isBinary(binary.str(), extension));
        EXPECT_FALSE(isBinary(text.str(), extension));
        // Of neither: what the extension says, as before
        EXPECT_EQ(isBinary("some other start", extension), extension);
        EXPECT_EQ(isBinary("", extension), extension);
    }
}

}  // namespace
