// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>
#include "src/App/InitApplication.h"

#include <App/Application.h>
#include <App/Document.h>
#include <App/GeoFeature.h>
#include <App/Link.h>
#include <App/Part.h>
#include <Base/Exception.h>
#include <Base/Interpreter.h>
#include <Base/Console.h>
#include <Mod/Import/App/ExportOCAF2.h>
#include <Mod/Part/App/PartFeature.h>

#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRep_Builder.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pnt.hxx>

#include <TDF_ChildIterator.hxx>
#include <TDocStd_Document.hxx>
#include <XCAFApp_Application.hxx>
#include <XCAFDoc_ColorTool.hxx>
#include <XCAFDoc_DocumentTool.hxx>
#include <XCAFDoc_ShapeTool.hxx>

// The "!hide"/"!show" colour marks a Link keeps in its ColoredElements reach
// the exported document without a view provider. ExportOCAF2 used to ask its
// colour callback for them, and only the GUI exporter's callback
// (ViewProvider::getElementColors) knew them: Import.export, the App
// exporter, dropped the marks silently. The callback here knows no colour at
// all, as the App exporter's knows none for a Link.

class ExportMarksTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        // A test binary is not where FreeCAD looks for its modules; see this
        // suite's CMakeLists.
        Base::Interpreter().runString("import sys; sys.path[:0] = ['" FC_BUILD_LIB_DIR
                                     "', '" FC_BUILD_MOD_PART_DIR
                                     "', '" FC_BUILD_MOD_MATERIAL_DIR "']");
        Base::Interpreter().runString("import Part");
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

    App::DocumentObject* addBox(const char* name, double x = 0)
    {
        auto box = static_cast<App::GeoFeature*>(_doc->addObject("Part::Box", name));
        box->Placement.setValue(Base::Placement(Base::Vector3d(x, 0, 0), Base::Rotation()));
        return box;
    }

    App::Link* addArray(bool showElement)
    {
        auto link = static_cast<App::Link*>(_doc->addObject("App::Link", "Array"));
        link->LinkedObject.setValue(addBox("Source"));
        link->ShowElement.setValue(showElement);
        link->ElementCount.setValue(3);
        return link;
    }

    static void mark(App::Link* link, const std::vector<std::string>& subs)
    {
        // What ViewProviderLink::setElementColors() stores for the marks
        link->ColoredElements.setValue(link, subs);
    }

    /// Exports \a obj the way Import.export does and counts the labels the
    /// result flags invisible.
    int invisibleCount(App::DocumentObject* obj, bool exportHidden = true)
    {
        _doc->recompute();
        Handle(XCAFApp_Application) app = XCAFApp_Application::GetApplication();
        Handle(TDocStd_Document) hDoc;
        app->NewDocument(TCollection_ExtendedString("MDTV-CAF"), hDoc);
        Import::ExportOCAF2 ocaf(hDoc, [](App::DocumentObject*, const char*) {
            return std::map<std::string, App::Color>();
        });
        Import::ExportOCAFOptions options;
        options.exportHidden = exportHidden;
        ocaf.setExportOptions(options);
        std::vector<App::DocumentObject*> objs {obj};
        try {
            ocaf.exportObjects(objs);
        }
        catch (...) {
            app->Close(hDoc);
            throw;
        }

        auto shapeTool = XCAFDoc_DocumentTool::ShapeTool(hDoc->Main());
        auto colorTool = XCAFDoc_DocumentTool::ColorTool(hDoc->Main());
        int count = 0;
        for (TDF_ChildIterator it(shapeTool->Label(), Standard_True); it.More(); it.Next()) {
            if (!colorTool->IsVisible(it.Value())) {
                ++count;
            }
        }
        app->Close(hDoc);
        return count;
    }

    std::string _docName;
    App::Document* _doc = nullptr;
};

TEST_F(ExportMarksTest, hideMarksACollapsedArrayElement)
{
    auto array = addArray(false);
    EXPECT_EQ(invisibleCount(array), 0);
    mark(array, {"1.!hide"});
    EXPECT_EQ(invisibleCount(array), 1);
}

TEST_F(ExportMarksTest, hideMarksAnExpandedArrayElement)
{
    auto array = addArray(true);
    EXPECT_EQ(invisibleCount(array), 0);
    mark(array, {"1.!hide"});
    EXPECT_EQ(invisibleCount(array), 1);
}

TEST_F(ExportMarksTest, showMarkOverridesAHiddenChild)
{
    auto part = static_cast<App::Part*>(_doc->addObject("App::Part", "Asm"));
    part->addObject(addBox("Box1"));
    auto box2 = addBox("Box2", 20);
    part->addObject(box2);
    box2->Visibility.setValue(false);
    auto link = static_cast<App::Link*>(_doc->addObject("App::Link", "Link"));
    link->LinkedObject.setValue(part);

    EXPECT_EQ(invisibleCount(link), 1);
    mark(link, {"Box2.!show"});
    EXPECT_EQ(invisibleCount(link), 0);
}

TEST_F(ExportMarksTest, hideMarksAChild)
{
    auto part = static_cast<App::Part*>(_doc->addObject("App::Part", "Asm"));
    part->addObject(addBox("Box1"));
    part->addObject(addBox("Box2", 20));
    auto link = static_cast<App::Link*>(_doc->addObject("App::Link", "Link"));
    link->LinkedObject.setValue(part);

    EXPECT_EQ(invisibleCount(link), 0);
    mark(link, {"Box1.!hide"});
    EXPECT_EQ(invisibleCount(link), 1);
}

// A container's shape is the compound of its shown children, so with every
// child hidden it has none, and the export used to stop there: no file, no
// error. Exporting hidden objects, the children go out flagged invisible.
TEST_F(ExportMarksTest, everyChildHiddenStillExports)
{
    auto part = static_cast<App::Part*>(_doc->addObject("App::Part", "Asm"));
    auto box1 = addBox("Box1");
    auto box2 = addBox("Box2", 20);
    part->addObject(box1);
    part->addObject(box2);
    box1->Visibility.setValue(false);
    box2->Visibility.setValue(false);
    EXPECT_EQ(invisibleCount(part), 2);

    auto link = static_cast<App::Link*>(_doc->addObject("App::Link", "Link"));
    link->LinkedObject.setValue(part);
    EXPECT_EQ(invisibleCount(link), 2);

    // One hidden by Visibility, the other by a mark
    box1->Visibility.setValue(true);
    mark(link, {"Box1.!hide"});
    EXPECT_EQ(invisibleCount(link), 2);
}

TEST_F(ExportMarksTest, nothingToExportIsAnError)
{
    auto part = static_cast<App::Part*>(_doc->addObject("App::Part", "Asm"));
    auto box = addBox("Box");
    part->addObject(box);
    box->Visibility.setValue(false);
    EXPECT_THROW(invisibleCount(part, false), Base::RuntimeError);
}

namespace
{
/// The warnings sent while it is attached
struct Warned: Base::ILogger
{
    std::vector<std::string> lines;
    Warned()
    {
        Base::Console().AttachObserver(this);
    }
    ~Warned() override
    {
        Base::Console().DetachObserver(this);
    }
    void SendLog(const std::string& /*notifiername*/,
                 const std::string& msg,
                 Base::LogStyle level,
                 Base::IntendedRecipient /*recipient*/,
                 Base::ContentType /*content*/) override
    {
        if (level == Base::LogStyle::Warning) {
            lines.push_back(msg);
        }
    }
    const char* Name() override
    {
        return "ExportMarksWarned";
    }
    int about(const std::string& text) const
    {
        int n = 0;
        for (auto& l : lines) {
            n += l.find(text) != std::string::npos ? 1 : 0;
        }
        return n;
    }
};
}  // namespace

// A container written as one shape (ExportAsOneShape: NIST STC-09's compound of
// its solid, shells and curves, read back as an object each) whose hidden
// member is points only: the writer puts a part's points in one set of its own,
// with no item to hide each by, so they go out shown. Said in the export's
// warnings, never lost silently; nothing said where nothing is lost.
TEST_F(ExportMarksTest, hiddenPointsOfOneShapeAreSaidWrittenShown)
{
    auto part = static_cast<App::Part*>(_doc->addObject("App::Part", "Product"));
    part->addDynamicProperty("App::PropertyBool", Import::ExportOCAF2::OneShapeProperty);
    static_cast<App::PropertyBool*>(
        part->getPropertyByName(Import::ExportOCAF2::OneShapeProperty))
        ->setValue(true);
    part->addObject(addBox("Box"));
    auto points = static_cast<Part::Feature*>(_doc->addObject("Part::Feature", "Points"));
    // Two points in one member: the count is of points, not of members
    TopoDS_Compound two;
    BRep_Builder builder;
    builder.MakeCompound(two);
    builder.Add(two, BRepBuilderAPI_MakeVertex(gp_Pnt(30, 0, 0)).Vertex());
    builder.Add(two, BRepBuilderAPI_MakeVertex(gp_Pnt(40, 0, 0)).Vertex());
    points->Shape.setValue(two);
    part->addObject(points);
    auto curve = static_cast<Part::Feature*>(_doc->addObject("Part::Feature", "Curve"));
    curve->Shape.setValue(
        TopoDS_Shape(BRepBuilderAPI_MakeEdge(gp_Pnt(0, 30, 0), gp_Pnt(10, 30, 0)).Edge()));
    part->addObject(curve);

    {
        // Points shown, the curve hidden: a curve is hidden as itself, so nothing is lost
        curve->Visibility.setValue(false);
        Warned warned;
        invisibleCount(part);
        EXPECT_EQ(warned.about("hidden points written shown"), 0);
    }
    {
        points->Visibility.setValue(false);
        Warned warned;
        invisibleCount(part);
        EXPECT_EQ(warned.about("2 hidden points written shown"), 1);
        EXPECT_EQ(warned.about("Product"), 1) << "the container not named";
    }
}
