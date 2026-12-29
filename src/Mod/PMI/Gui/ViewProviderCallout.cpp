// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>
#include <set>
#include <utility>

#include <BRepAdaptor_Curve.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <GCPnts_TangentialDeflection.hxx>
#include <Geom_Line.hxx>
#include <Poly_Triangulation.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Iterator.hxx>
#include <TopoDS_Vertex.hxx>
#include <Bnd_Box.hxx>
#include <BRepBndLib.hxx>
#include <TopTools_IndexedMapOfShape.hxx>

#include <Inventor/SoPickedPoint.h>
#include <Inventor/actions/SoGetMatrixAction.h>
#include <Inventor/actions/SoRayPickAction.h>
#include <Inventor/actions/SoSearchAction.h>
#include <Inventor/nodes/SoCamera.h>
#include <Inventor/nodes/SoCoordinate3.h>
#include <Inventor/nodes/SoDrawStyle.h>
#include <Inventor/nodes/SoIndexedFaceSet.h>
#include <Inventor/nodes/SoIndexedLineSet.h>
#include <Inventor/nodes/SoLightModel.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoShapeHints.h>
#include <Inventor/nodes/SoGroup.h>
#include <Inventor/nodes/SoSwitch.h>
#include <Inventor/nodes/SoTransform.h>

#include <App/Application.h>
#include <Gui/Inventor/SoAutoZoomTranslation.h>
#include <App/Document.h>
#include <App/DocumentObserver.h>
#include <App/ElementNamingUtils.h>
#include <Base/Parameter.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/Inventor/DistinctColor.h>
#include <Gui/Inventor/So3DAnnotation.h>
#include <Gui/MDIView.h>
#include <Gui/MainWindow.h>
#include <Gui/Tree.h>
#include <Gui/Utilities.h>
#include <Gui/ViewParams.h>
#include <Gui/ViewerContext.h>
#include <Gui/Selection/Selection.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Api.h>
#include <Mod/PMI/App/Callout.h>
#include <Mod/PMI/App/Datum.h>
#include <Mod/PMI/App/Dimension.h>
#include <Mod/PMI/App/GeometricTolerance.h>
#include <Mod/PMI/App/Note.h>
#include <Mod/PMI/App/TolerancedFeature.h>
#include <Mod/PMI/App/View.h>

#include <QAction>
#include <QApplication>
#include <QCursor>
#include <QMenu>
#include <QMouseEvent>
#include <QStringList>
#include <QTimer>

#include <Gui/Control.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>

#include "ActiveDatum.h"
#include "TaskCallout.h"
#include "TaskClip.h"
#include "ViewProviderCallout.h"
#include "ViewProviderView.h"

using namespace PMIGui;

namespace
{
/** The colour of a new annotation, and the one it was until stage 33.
 *
 * Until then the strokes carried their colour twice (diffuse and emissive),
 * and the render engine, which adds the two, drew the default
 * (0.1, 0.25, 0.6) as (39, 90, 209) of 255: that is what annotations have
 * looked like in the 3D view. Drawn in the colour set (register 1112) they
 * would all have turned darker, a change nobody asked for. So the default
 * is what was seen, and a document that stored the default of before is
 * read as having the default of now (finishRestoring()). The module was in
 * no release, and nobody chose that dark blue by hand; a colour that was
 * set is drawn as set.
 */
const Base::Color defaultColor(39 / 255.0f, 90 / 255.0f, 209 / 255.0f);
const Base::Color formerDefaultColor(0.1f, 0.25f, 0.6f);
}  // namespace

// ---- ShapeLines ----

ShapeLines::ShapeLines()
{
    _root = new SoSeparator;
    _root->ref();
    auto light = new SoLightModel;
    light->model = SoLightModel::BASE_COLOR;
    _root->addChild(light);
    _material = new SoMaterial;
    _root->addChild(_material);
    _style = new SoDrawStyle;
    _style->lineWidth = 1.5f;
    _root->addChild(_style);
    auto hints = new SoShapeHints;
    hints->vertexOrdering = SoShapeHints::UNKNOWN_ORDERING;
    _root->addChild(hints);
    _lineCoords = new SoCoordinate3;
    _root->addChild(_lineCoords);
    _lines = new SoIndexedLineSet;
    _root->addChild(_lines);
    _faceCoords = new SoCoordinate3;
    _root->addChild(_faceCoords);
    _faces = new SoIndexedFaceSet;
    _root->addChild(_faces);
    // The fills' rims, a pixel wide and never dashed: a glyph's strokes are
    // thinner than a pixel once the view is out a little, and a fill that
    // thin is rasterized in dots -- the lettering unreadable, where a line
    // stays whole (the graphic a STEP file brings, all lines, reads fine)
    auto rims = new SoSeparator;
    auto rimStyle = new SoDrawStyle;
    rimStyle->lineWidth = 1.0f;
    rims->addChild(rimStyle);
    _rimCoords = new SoCoordinate3;
    rims->addChild(_rimCoords);
    _rims = new SoIndexedLineSet;
    rims->addChild(_rims);
    _root->addChild(rims);
    setColor(defaultColor.r, defaultColor.g, defaultColor.b);
}

ShapeLines::~ShapeLines()
{
    _root->unref();
}

void ShapeLines::setColor(float r, float g, float b)
{
    // Its colour and nothing beside: unlit (BASE_COLOR), it is drawn in the
    // diffuse colour, which is also the one a highlight replaces. With the
    // same colour as an emissive one the highlight was drawn on top of it --
    // a blue label under a blue highlight did not change to the eye, and
    // under a yellow one it was neither colour (register 1112)
    _material->diffuseColor.setValue(r, g, b);
}

void ShapeLines::setLineWidth(float w)
{
    _style->lineWidth = w;
}

void ShapeLines::color(float& r, float& g, float& b) const
{
    _material->diffuseColor[0].getValue(r, g, b);
}

float ShapeLines::lineWidth() const
{
    return _style->lineWidth.getValue();
}

void ShapeLines::setDashed(bool dashed)
{
    _style->linePattern = dashed ? 0xf0f0 : 0xffff;
}

namespace
{
/// \a edge as a polyline: a segment for a line, a curve followed
void strokeEdge(const TopoDS_Edge& edge, std::vector<SbVec3f>& lp, std::vector<int32_t>& li)
{
    TopoDS_Vertex v1, v2;
    TopExp::Vertices(edge, v1, v2);
    if (v1.IsNull() || v2.IsNull() || BRep_Tool::Degenerated(edge)) {
        return;
    }
    double first, last;
    Handle(Geom_Curve) curve = BRep_Tool::Curve(edge, first, last);
    if (!curve.IsNull() && !curve->IsKind(STANDARD_TYPE(Geom_Line))) {
        try {
            BRepAdaptor_Curve adapt(edge);
            Bnd_Box box;
            BRepBndLib::Add(edge, box);
            double size = box.IsVoid() ? 0 : std::sqrt(box.SquareExtent());
            GCPnts_TangentialDeflection points(adapt, 0.2, std::max(1e-3, size * 0.005));
            if (points.NbPoints() > 2) {
                for (int k = 1; k <= points.NbPoints(); ++k) {
                    gp_Pnt p = points.Value(k);
                    li.push_back(int32_t(lp.size()));
                    lp.emplace_back(float(p.X()), float(p.Y()), float(p.Z()));
                }
                li.push_back(-1);
                return;
            }
        }
        catch (const Standard_Failure&) {
            // Drawn as the segment between its ends
        }
    }
    gp_Pnt a = BRep_Tool::Pnt(v1), b = BRep_Tool::Pnt(v2);
    int32_t n = int32_t(lp.size());
    lp.emplace_back(float(a.X()), float(a.Y()), float(a.Z()));
    lp.emplace_back(float(b.X()), float(b.Y()), float(b.Z()));
    li.push_back(n);
    li.push_back(n + 1);
    li.push_back(-1);
}
}  // namespace

void ShapeLines::set(const TopoDS_Shape& shape)
{
    std::vector<SbVec3f> lp;
    std::vector<int32_t> li;
    std::vector<SbVec3f> fp;
    std::vector<int32_t> fi;
    std::vector<SbVec3f> rp;
    std::vector<int32_t> ri;
    if (!shape.IsNull()) {
        // Strokes: the edges no face holds. Ours are each a segment, arcs
        // included; a file's graphic may have curves, which are followed
        for (TopExp_Explorer xp(shape, TopAbs_EDGE, TopAbs_FACE); xp.More(); xp.Next()) {
            strokeEdge(TopoDS::Edge(xp.Current()), lp, li);
        }
        // Fills: planar polygons, meshed exactly; a glyph's faces are shared
        // between its copies and meshed once
        BRepMesh_IncrementalMesh(shape, 0.01, false, 0.5, false);
        for (TopExp_Explorer xp(shape, TopAbs_FACE); xp.More(); xp.Next()) {
            const TopoDS_Face& face = TopoDS::Face(xp.Current());
            TopLoc_Location loc;
            Handle(Poly_Triangulation) tri = BRep_Tool::Triangulation(face, loc);
            if (tri.IsNull()) {
                continue;
            }
            gp_Trsf trsf = loc.Transformation();
            int32_t base = int32_t(fp.size());
            for (int i = 1; i <= tri->NbNodes(); ++i) {
                gp_Pnt p = tri->Node(i).Transformed(trsf);
                fp.emplace_back(float(p.X()), float(p.Y()), float(p.Z()));
            }
            for (int i = 1; i <= tri->NbTriangles(); ++i) {
                int a, b, c;
                tri->Triangle(i).Get(a, b, c);
                fi.push_back(base + a - 1);
                fi.push_back(base + b - 1);
                fi.push_back(base + c - 1);
                fi.push_back(-1);
            }
            for (TopExp_Explorer ex(face, TopAbs_EDGE); ex.More(); ex.Next()) {
                strokeEdge(TopoDS::Edge(ex.Current()), rp, ri);
            }
        }
    }
    _lineCoords->point.setValues(0, int(lp.size()), lp.data());
    _lineCoords->point.setNum(int(lp.size()));
    _lines->coordIndex.setValues(0, int(li.size()), li.data());
    _lines->coordIndex.setNum(int(li.size()));
    _faceCoords->point.setValues(0, int(fp.size()), fp.data());
    _faceCoords->point.setNum(int(fp.size()));
    _faces->coordIndex.setValues(0, int(fi.size()), fi.data());
    _faces->coordIndex.setNum(int(fi.size()));
    _rimCoords->point.setValues(0, int(rp.size()), rp.data());
    _rimCoords->point.setNum(int(rp.size()));
    _rims->coordIndex.setValues(0, int(ri.size()), ri.data());
    _rims->coordIndex.setNum(int(ri.size()));
}

void ShapeLines::setOutline(const TopoDS_Shape& shape, double deflection)
{
    std::vector<SbVec3f> lp;
    std::vector<int32_t> li;
    if (!shape.IsNull()) {
        TopTools_IndexedMapOfShape edges;
        TopExp::MapShapes(shape, TopAbs_EDGE, edges);
        for (int i = 1; i <= edges.Extent(); ++i) {
            const TopoDS_Edge& edge = TopoDS::Edge(edges(i));
            if (BRep_Tool::Degenerated(edge)) {
                continue;
            }
            try {
                BRepAdaptor_Curve curve(edge);
                GCPnts_TangentialDeflection points(curve, 0.2, deflection);
                for (int k = 1; k <= points.NbPoints(); ++k) {
                    gp_Pnt p = points.Value(k);
                    li.push_back(int32_t(lp.size()));
                    lp.emplace_back(float(p.X()), float(p.Y()), float(p.Z()));
                }
                li.push_back(-1);
            }
            catch (const Standard_Failure&) {
                continue;
            }
        }
    }
    _lineCoords->point.setValues(0, int(lp.size()), lp.data());
    _lineCoords->point.setNum(int(lp.size()));
    _lines->coordIndex.setValues(0, int(li.size()), li.data());
    _lines->coordIndex.setNum(int(li.size()));
    _faceCoords->point.setNum(0);
    _faces->coordIndex.setNum(0);
    _rimCoords->point.setNum(0);
    _rims->coordIndex.setNum(0);
}

namespace
{

/// The colour of what is selected, or of what the pointer is over, from the
/// preferences as the model shows them. With \a own, the colour of the thing
/// lit, it is made distinct from that where the two are close, as a shape's
/// highlight is
Base::Color lightColor(ViewProviderCallout::Light how, const Base::Color* own = nullptr)
{
    Base::Color c;
    c.setPackedValue(static_cast<uint32_t>(how == ViewProviderCallout::Light::Hovered
                                               ? Gui::ViewParams::getHighlightColor()
                                               : Gui::ViewParams::getSelectionColor()));
    if (own) {
        SbColor distinct;
        if (makeDistinctColor(distinct, SbColor(c.r, c.g, c.b), SbColor(own->r, own->g, own->b))) {
            c.set(distinct[0], distinct[1], distinct[2]);
        }
    }
    return c;
}

ViewProviderCallout* calloutView(App::DocumentObject* obj)
{
    return dynamic_cast<ViewProviderCallout*>(Gui::Application::Instance->getViewProvider(obj));
}

/// The one that is lit by itself: under the pointer with its panel up
App::DocumentObjectT hoveredInEdit;

/** A double click in a 3D view on an annotation opens its panel, as one on
 * its entry in the tree does (register 974). The view itself has no double
 * click of its own: the annotation is the one lit under the pointer, or,
 * with the lighting switched off, the one the first of the two clicks
 * picked. The click is not taken from the view; the panel opens after it.
 */
class DoubleClick: public QObject
{
public:
    static void start()
    {
        // Lives as long as the application: never deleted
        static DoubleClick* instance = new DoubleClick;
        (void)instance;
    }

private:
    DoubleClick()
    {
        qApp->installEventFilter(this);
    }

    static App::DocumentObject* leafOf(App::DocumentObject* top, const char* sub)
    {
        if (!top || !top->isAttachedToDocument()) {
            return nullptr;
        }
        return sub && *sub ? top->getSubObject(sub) : top;
    }

    static PMI::Callout* pointedAt()
    {
        const auto& pre = Gui::Selection().getPreselection();
        if (pre.pDocName && pre.pObjectName && *pre.pObjectName) {
            auto doc = App::GetApplication().getDocument(pre.pDocName);
            return freecad_cast<PMI::Callout*>(
                leafOf(doc ? doc->getObject(pre.pObjectName) : nullptr, pre.pSubName));
        }
        auto picked = Gui::Selection().getCompleteSelection(Gui::ResolveMode::NoResolve);
        if (picked.size() == 1) {
            return freecad_cast<PMI::Callout*>(leafOf(picked[0].pObject, picked[0].SubName));
        }
        return nullptr;
    }

    bool eventFilter(QObject* watched, QEvent* ev) override
    {
        // The pointer gone from the view, to the tree say, an annotation being
        // edited no longer lights itself: pointed at in the tree the view
        // lights it, which goes by the colour it finds there (register 1156)
        if (ev->type() == QEvent::Leave && qobject_cast<Gui::View3DInventorViewer*>(watched)) {
            if (auto obj = hoveredInEdit.getObject()) {
                if (auto vp = calloutView(obj)) {
                    vp->setHovered(false);
                }
            }
        }
        if (_pending || ev->type() != QEvent::MouseButtonDblClick
            || static_cast<QMouseEvent*>(ev)->button() != Qt::LeftButton) {
            return false;
        }
        bool inView = false;
        for (auto w = qobject_cast<QWidget*>(watched); w && !inView; w = w->parentWidget()) {
            inView = qobject_cast<Gui::View3DInventorViewer*>(w) != nullptr;
        }
        auto callout = inView ? pointedAt() : nullptr;
        if (!callout) {
            return false;
        }
        // The event reaches the view's widget and then its parents: once
        _pending = true;
        App::DocumentObjectT target(callout);
        QTimer::singleShot(0, this, [this, target]() {
            _pending = false;
            auto vp = freecad_cast<ViewProviderCallout*>(
                Gui::Application::Instance->getViewProvider(target.getObject()));
            if (vp) {
                vp->doubleClicked();
            }
        });
        return false;
    }

    bool _pending = false;
};

/** Cross-highlighting (docs/GDandT.md sec 6.5), one observer for every
 * callout: a callout selected or preselected outlines its faces, a PMI view
 * selected or preselected in the tree lights the callouts in it (1127). Worked
 * out once the selection settles, not per message.
 *
 * What is lit here lets go at the message itself, though: the view may light
 * the callout with the very next one, and goes by the colour it finds there.
 *
 * Not the other way: a face lights nothing but itself. Until register 1156
 * the callouts that apply to it lit with it, which made no sense to the user
 * ("why dimension turns blue when point at a face it belongs to"); and the
 * view, lighting a callout already in the highlight's colour as the pointer
 * went on to it, took that for its own and drew a third colour, red for a
 * blue highlight. PMI_SelectAttached asks for them instead.
 */
class CrossHighlight: public Gui::SelectionObserver
{
public:
    CrossHighlight()
        : Gui::SelectionObserver(true, Gui::ResolveMode::NoResolve)
    {}

    static void start()
    {
        // Lives as long as the selection it watches: never deleted
        static CrossHighlight* instance = new CrossHighlight;
        (void)instance;
    }

private:
    void onSelectionChanged(const Gui::SelectionChanges& msg) override
    {
        switch (msg.Type) {
            case Gui::SelectionChanges::ClrSelection:
                unlight(ViewProviderCallout::Light::Selected);
                break;
            case Gui::SelectionChanges::RmvPreselect:
                unlight(ViewProviderCallout::Light::Hovered);
                break;
            case Gui::SelectionChanges::AddSelection:
            case Gui::SelectionChanges::SetPreselect:
                // The view lights it from here on (register 1211)
                leaveToView(msg.Object.getSubObject());
                break;
            case Gui::SelectionChanges::RmvSelection:
            case Gui::SelectionChanges::SetSelection:
                break;
            default:
                return;
        }
        if (!_pending) {
            _pending = true;
            QTimer::singleShot(0, [this]() { update(); });
        }
    }

    /// Lit by the view now, it no longer lights itself
    void leaveToView(App::DocumentObject* obj)
    {
        auto callout = freecad_cast<PMI::Callout*>(obj);
        auto vp = callout ? calloutView(callout) : nullptr;
        if (vp) {
            vp->setLitByView(true);
            // Looked at again in update(), which may find it let go of since
            _outlined.emplace_back(callout);
        }
    }

    /// Those lit as \a how in their own colour again
    void unlight(ViewProviderCallout::Light how)
    {
        for (auto& o : _lit) {
            auto obj = o.getObject();
            auto vp = obj ? calloutView(obj) : nullptr;
            if (vp && vp->lit() == how) {
                vp->setLit(ViewProviderCallout::Light::None);
            }
        }
    }

    /// One pick: a callout outlines, a PMI view lights those in it
    void consider(App::DocumentObject* top, const char* sub,
                  std::set<App::DocumentObject*>& outlined, std::set<App::DocumentObject*>& lit)
    {
        if (!top || !top->isAttachedToDocument()) {
            return;
        }
        App::DocumentObject* leaf = sub && *sub ? top->getSubObject(sub) : top;
        if (auto callout = freecad_cast<PMI::Callout*>(leaf)) {
            outlined.insert(callout);
            return;
        }
        if (auto view = freecad_cast<PMI::View*>(leaf)) {
            // Picked in the tree: which annotations are in it (1127)
            for (auto obj : view->members()) {
                lit.insert(obj);
            }
        }
    }

    void update()
    {
        _pending = false;
        using Light = ViewProviderCallout::Light;
        std::set<App::DocumentObject*> outlined, lit;
        for (auto& sel : Gui::Selection().getCompleteSelection(Gui::ResolveMode::NoResolve)) {
            consider(sel.pObject, sel.SubName, outlined, lit);
        }
        // What the pointer is over: in the pre-selection's colour, the rest
        // in the selection's -- under the pointer wins, as on a shape
        std::set<App::DocumentObject*> hoverOutlined, hoverLit;
        const auto& pre = Gui::Selection().getPreselection();
        if (pre.pDocName && pre.pObjectName && *pre.pObjectName) {
            if (auto doc = App::GetApplication().getDocument(pre.pDocName)) {
                consider(doc->getObject(pre.pObjectName), pre.pSubName, hoverOutlined, hoverLit);
            }
        }
        outlined.insert(hoverOutlined.begin(), hoverOutlined.end());
        lit.insert(hoverLit.begin(), hoverLit.end());
        // One that is itself picked, or under the pointer, the view lights
        for (auto obj : outlined) {
            lit.erase(obj);
        }
        for (auto& o : _lit) {
            auto obj = o.getObject();
            if (obj && !lit.count(obj)) {
                if (auto vp = calloutView(obj)) {
                    vp->setLit(Light::None);
                }
            }
        }
        _lit.clear();
        for (auto obj : lit) {
            if (auto vp = calloutView(obj)) {
                vp->setLit(hoverLit.count(obj) ? Light::Hovered : Light::Selected);
                _lit.emplace_back(obj);
            }
        }
        for (auto& o : _outlined) {
            auto obj = o.getObject();
            if (obj && !outlined.count(obj)) {
                if (auto vp = calloutView(obj)) {
                    vp->showFaces(Light::None);
                    vp->setLitByView(false);
                }
            }
        }
        _outlined.clear();
        for (auto obj : outlined) {
            if (auto vp = calloutView(obj)) {
                vp->setLitByView(true);
                vp->showFaces(hoverOutlined.count(obj) ? Light::Hovered : Light::Selected);
                _outlined.emplace_back(obj);
            }
        }
    }

    bool _pending = false;
    std::vector<App::DocumentObjectT> _outlined;
    std::vector<App::DocumentObjectT> _lit;
};

}  // namespace

// ---- ViewProviderCallout ----

PROPERTY_SOURCE(PMIGui::ViewProviderCallout, Gui::ViewProviderDocumentObject)

namespace
{
App::PropertyFloatConstraint::Constraints lineWidthRange = {0.5, 10.0, 0.5};

/// What is taken of a reference's faces, as construction geometry: its
/// axis, its centre point, its centre plane as the outline; null where it is
/// the faces themselves, which the part draws
TopoDS_Shape constructionOf(const PMI::ElementReference& ref)
{
    bool derived = ref.getKind() == PMI::ElementReference::Axis
        || ref.getKind() == PMI::ElementReference::CentrePlane
        || ref.getKind() == PMI::ElementReference::CentrePoint
        || ref.getKind() == PMI::ElementReference::Apex;
    if (!derived) {
        return TopoDS_Shape();
    }
    TopoDS_Shape shape = ref.shape();
    if (!shape.IsNull() && shape.ShapeType() == TopAbs_FACE) {
        BRep_Builder builder;
        TopoDS_Compound comp;
        builder.MakeCompound(comp);
        for (TopExp_Explorer xp(shape, TopAbs_EDGE); xp.More(); xp.Next()) {
            builder.Add(comp, xp.Current());
        }
        shape = comp;
    }
    return shape;
}
}  // namespace

ViewProviderCallout::ViewProviderCallout()
{
    ADD_PROPERTY_TYPE(Color, (defaultColor), "PMI", App::Prop_None,
                      "Its colour while all is well");
    ADD_PROPERTY_TYPE(LineWidth, (1.5), "PMI", App::Prop_None, "The width of its strokes");
    LineWidth.setConstraints(&lineWidthRange);
}

ViewProviderCallout::~ViewProviderCallout() = default;

void ViewProviderCallout::finishRestoring()
{
    ViewProviderDocumentObject::finishRestoring();
    if (Color.getValue().getPackedValue() == formerDefaultColor.getPackedValue()) {
        Color.setValue(defaultColor);
    }
    // Its letter and number are read now
    if (!treeItemText().isEmpty()) {
        Gui::TreeItemText::changed(*this);
    }
}

void ViewProviderCallout::attach(App::DocumentObject* obj)
{
    ViewProviderDocumentObject::attach(obj);
    // On top of the model, with depth among its own lines and fills. The
    // priority is what the render cache orders by; at 0 it is drawn as the
    // model is, and hidden by it (seen: a datum on the bottom face, from
    // above). 1, as the on-view labels are.
    auto top = new Gui::So3DAnnotation;
    top->priority = 1;
    // Hidden in a view whose active PMI view does not show it by that
    // view's own visibility, never here: each view hides its own (sec 6.3)
    _body = new SoGroup;
    _body->addChild(_drawing.root());
    _turning = new SoSeparator;
    _body->addChild(_turning);
    top->addChild(_body);
    // Its faces, outlined while it is picked: shown through the model
    _cross = new SoSwitch;
    _cross->addChild(_outline.root());
    // and what is taken of them, as construction geometry
    _cross->addChild(_derived.root());
    _cross->whichChild = SO_SWITCH_NONE;
    _outline.setLineWidth(3.0f);
    _derived.setColor(0.2f, 0.5f, 0.25f);
    _derived.setDashed(true);
    top->addChild(_cross);
    addDisplayMaskMode(top, "Callout");
    refresh();
    refilter();
    CrossHighlight::start();
    DoubleClick::start();
}

void ViewProviderCallout::showFaces(Light how)
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    if (!callout || !_cross) {
        return;
    }
    if (how == Light::None) {
        _outlined = how;
        _cross->whichChild = SO_SWITCH_NONE;
        _outline.setOutline(TopoDS_Shape(), 1.0);
        _derived.set(TopoDS_Shape());
        return;
    }
    // The faces themselves, also for a derived axis or plane; and that axis
    // or plane, dashed: shown while the callout is picked, not at all times
    // (the user, 2026-12-23)
    BRep_Builder builder;
    TopoDS_Compound comp;
    builder.MakeCompound(comp);
    TopoDS_Compound taken;
    builder.MakeCompound(taken);
    Bnd_Box box;
    for (auto feat : PMI::Api::referencesOf(callout)) {
        TopoDS_Shape faces = feat->savedGeometry();
        if (faces.IsNull()) {
            faces = feat->shape();
        }
        if (!faces.IsNull()) {
            builder.Add(comp, faces);
            BRepBndLib::Add(faces, box);
        }
        TopoDS_Shape construction = constructionOf(*feat);
        if (!construction.IsNull()) {
            builder.Add(taken, construction);
        }
    }
    _derived.set(taken);
    double deflection = box.IsVoid() ? 0.1 : std::max(1e-3, 0.002 * std::sqrt(box.SquareExtent()));
    _outlined = how;
    colourOutline();
    _outline.setOutline(comp, deflection);
    _cross->whichChild = SO_SWITCH_ALL;
}

Base::Color ViewProviderCallout::ownColor() const
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    switch (callout ? callout->getState() : PMI::Annotation::Ok) {
        case PMI::Annotation::Remapped:
            return Base::Color(0.85f, 0.55f, 0.0f);
        case PMI::Annotation::Broken:
        case PMI::Annotation::Invalid:
            return Base::Color(0.85f, 0.1f, 0.1f);
        default:
            return Color.getValue();
    }
}

void ViewProviderCallout::colourOutline()
{
    // The outline is part of what the view lights when the annotation is
    // selected or under the pointer, and it is shown only then: in the
    // annotation's own colour it comes out as the annotation does -- the
    // highlight's colour, another where that is close to its own. Given the
    // highlight's colour itself it was "too close" to that very colour, and
    // the view drew it in a third (register 1112). So too with its panel up,
    // where it was given the colour until register 1156: pointed at in the
    // tree the view does light it there, and the outline came out red
    const Base::Color c = ownColor();
    _outline.setColor(c.r, c.g, c.b);
}

ViewProviderCallout::Light ViewProviderCallout::litByItself() const
{
    if (_litByView) {
        return Light::None;
    }
    return _hovered ? Light::Hovered : _lit;
}

void ViewProviderCallout::setLit(Light how)
{
    const Light was = litByItself();
    _lit = how;
    if (litByItself() != was) {
        refresh();
    }
}

void ViewProviderCallout::setLitByView(bool on)
{
    const Light was = litByItself();
    _litByView = on;
    if (litByItself() != was) {
        refresh();
    }
}

void ViewProviderCallout::setHovered(bool on)
{
    if (_hovered == on) {
        return;
    }
    const Light was = litByItself();
    _hovered = on;
    if (on) {
        hoveredInEdit = App::DocumentObjectT(getObject());
    }
    else if (hoveredInEdit.getObject() == getObject()) {
        // Not where the pointer went on to another one, which is on record now
        hoveredInEdit = App::DocumentObjectT();
    }
    if (litByItself() != was) {
        refresh();
    }
}

bool ViewProviderCallout::canDelete(App::DocumentObject* obj) const
{
    return (obj && obj->isDerivedFrom<PMI::View>())
        || ViewProviderDocumentObject::canDelete(obj);
}

void ViewProviderCallout::refilter()
{
    if (auto obj = getObject()) {
        ViewProviderView::relayerAll(obj->getDocument());
    }
}

void ViewProviderCallout::setupContextMenu(QMenu* menu, QObject* receiver, const char* member)
{
    if (auto callout = freecad_cast<PMI::Callout*>(getObject());
        callout && !callout->referenceSides().empty()) {
        auto act = menu->addAction(
            QCoreApplication::translate("PMIGui::ViewProviderCallout", "Reattach"));
        act->setObjectName(QStringLiteral("PMIReattach"));
        act->setToolTip(QCoreApplication::translate(
            "PMIGui::ViewProviderCallout",
            "Pick anew the face, edge or point of the part this annotation is on"));
        App::DocumentObjectT which(callout);
        QObject::connect(act, &QAction::triggered, act, [which]() {
            auto vp = freecad_cast<ViewProviderCallout*>(
                Gui::Application::Instance->getViewProvider(which.getObject()));
            if (vp) {
                vp->reattach();
            }
        });
    }
    // The next datum targets go to it (register 1386). The desktop's: which is
    // active its 3D views say
    if (auto datum = freecad_cast<PMI::Datum*>(getObject());
        datum && datum->getDocument() && !Gui::ViewerContext::current()) {
        const bool on = ActiveDatum::of(datum->getDocument()) == datum;
        auto act = menu->addAction(
            on ? QCoreApplication::translate("PMIGui::ViewProviderCallout", "Let go")
               : QCoreApplication::translate("PMIGui::ViewProviderCallout", "Make active"));
        act->setObjectName(QStringLiteral("PMIDatumActive"));
        act->setToolTip(QCoreApplication::translate(
            "PMIGui::ViewProviderCallout",
            "The next datum targets are made for the active datum, with no need to select it"));
        App::DocumentObjectT which(datum);
        QObject::connect(act, &QAction::triggered, act, [which, on]() {
            auto obj = freecad_cast<PMI::Datum*>(which.getObject());
            if (obj && on) {
                ActiveDatum::letGo(obj->getDocument());
            }
            else if (obj) {
                ActiveDatum::set(obj);
            }
        });
    }
    ViewProviderView::addRemoveFromView(menu, freecad_cast<PMI::Callout*>(getObject()));
    ViewProviderView::addViewsMenu(menu, freecad_cast<PMI::Callout*>(getObject()));
    ViewProviderDocumentObject::setupContextMenu(menu, receiver, member);
}

std::vector<std::string> ViewProviderCallout::getDisplayModes() const
{
    return {"Callout"};
}

void ViewProviderCallout::setDisplayMode(const char* mode)
{
    setDisplayMaskMode("Callout");
    ViewProviderDocumentObject::setDisplayMode(mode);
}

void ViewProviderCallout::refresh()
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    if (!callout) {
        return;
    }
    Base::Color own = ownColor();
    colourOutline();
    // Lit by itself: under the pointer in its edit, and by a PMI view it is
    // in, unless the view lights it. In the colours the view lights with,
    // each made distinct from its own where the two are close
    const Light how = litByItself();
    if (how != Light::None) {
        own = lightColor(how, &own);
    }
    _drawing.setColor(own.r, own.g, own.b);
    _drawing.setLineWidth(float(LineWidth.getValue()));
    // A copy: getShape() gives a TopoShape by value, and a reference into
    // it dangles past this statement (MSVC drew nothing through it)
    const TopoDS_Shape shape = callout->Presentation.getShape().getShape();
    const std::vector<Base::Vector3d>& at = callout->UprightAt.getValues();
    // What stays, then each part that turns; a shape not so made (a file's
    // graphic) is drawn as it is
    std::vector<TopoDS_Shape> parts;
    if (!at.empty() && !shape.IsNull() && shape.ShapeType() == TopAbs_COMPOUND) {
        for (TopoDS_Iterator it(shape); it.More(); it.Next()) {
            parts.push_back(it.Value());
        }
    }
    if (parts.size() != at.size() + 1) {
        _drawing.set(shape);
        setUprights(0);
        return;
    }
    _drawing.set(parts[0]);
    setUprights(at.size());
    const Base::Placement plane = callout->Plane.getValue();
    for (std::size_t i = 0; i < at.size(); ++i) {
        // In a frame of its own: the plane's, at the point it turns about
        Base::Placement frame = plane * Base::Placement(at[i], Base::Rotation());
        gp_Trsf trsf;
        Part::TopoShape::convertTogpTrsf(frame.toMatrix(), trsf);
        _uprights[i]->set(parts[i + 1].Moved(TopLoc_Location(trsf.Inverted())));
        auto sep = static_cast<SoSeparator*>(_turning->getChild(int(i)));
        auto xf = static_cast<SoTransform*>(sep->getChild(0));
        const Base::Vector3d& pos = frame.getPosition();
        double q0, q1, q2, q3;
        frame.getRotation().getValue(q0, q1, q2, q3);
        xf->translation.setValue(float(pos.x), float(pos.y), float(pos.z));
        xf->rotation.setValue(float(q0), float(q1), float(q2), float(q3));
    }
}

void ViewProviderCallout::setUprights(std::size_t count)
{
    // One per part: its frame, the turn, its strokes and fills
    while (_uprights.size() > count) {
        _uprights.pop_back();
        _turning->removeChild(_turning->getNumChildren() - 1);
    }
    while (_uprights.size() < count) {
        auto sep = new SoSeparator;
        sep->addChild(new SoTransform);
        auto turn = new Gui::SoAutoZoomTranslation;
        // Not sized to the screen: the drawing keeps the model's size
        turn->scaleFactor = 0.0f;
        turn->datumFlip = TRUE;
        // Its own local Z, the plane's normal, however the part is placed
        turn->flipNormal.setValue(0.0f, 0.0f, 0.0f);
        sep->addChild(turn);
        _uprights.push_back(std::make_unique<ShapeLines>());
        sep->addChild(_uprights.back()->root());
        _turning->addChild(sep);
    }
    // The colour and the width of the rest
    float r, g, b;
    _drawing.color(r, g, b);
    for (auto& u : _uprights) {
        u->setColor(r, g, b);
        u->setLineWidth(_drawing.lineWidth());
    }
}

void ViewProviderCallout::updateData(const App::Property* prop)
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    if (callout && (prop == &callout->Presentation || prop == &callout->Condition)) {
        refresh();
    }
    else if (callout && prop == &callout->Views) {
        refilter();
        ViewProviderView::regroup(callout->getSet());
    }
    ViewProviderDocumentObject::updateData(prop);
    auto datum = freecad_cast<PMI::Datum*>(callout);
    auto target = freecad_cast<PMI::DatumTarget*>(callout);
    if ((!datum && !target) || callout->getDocument()->testStatus(App::Document::Restoring)) {
        return;
    }
    if (target && prop == &target->Number) {
        Gui::TreeItemText::changed(*this);
    }
    else if (datum && (prop == &datum->Letter || prop == &datum->Targets)) {
        if (prop == &datum->Targets) {
            ViewProviderView::regroup(datum->getSet());
        }
        Gui::TreeItemText::changed(*this);
        for (auto one : datum->getTargets()) {
            if (auto vp = freecad_cast<ViewProviderCallout*>(
                    Gui::Application::Instance->getViewProvider(one))) {
                Gui::TreeItemText::changed(*vp);
            }
        }
    }
}

QString ViewProviderCallout::treeItemText() const
{
    auto obj = getObject();
    if (!obj || !obj->isAttachedToDocument()
        || obj->Label.getStrValue() != obj->getNameInDocument()) {
        return {};
    }
    if (auto datum = freecad_cast<PMI::Datum*>(obj)) {
        return QCoreApplication::translate("PMIGui::ViewProviderCallout", "Datum %1")
            .arg(QString::fromUtf8(datum->Letter.getValue()));
    }
    auto target = freecad_cast<PMI::DatumTarget*>(obj);
    return target && target->getDatum() ? QString::fromUtf8(target->label().c_str()) : QString();
}

std::vector<App::DocumentObject*> ViewProviderCallout::claimChildren() const
{
    std::vector<App::DocumentObject*> res;
    if (auto datum = freecad_cast<PMI::Datum*>(getObject())) {
        for (auto target : datum->getTargets()) {
            // A target of another part's datum is no child here: a script's
            if (target->getDatum() == datum && target->getSet() == datum->getSet()) {
                res.push_back(target);
            }
        }
    }
    return res;
}

bool ViewProviderCallout::canDropObjects() const
{
    return freecad_cast<PMI::Datum*>(getObject()) != nullptr;
}

bool ViewProviderCallout::canDropObject(App::DocumentObject* obj) const
{
    auto datum = freecad_cast<PMI::Datum*>(getObject());
    auto target = freecad_cast<PMI::DatumTarget*>(obj);
    if (!datum || !target || !datum->getSet()) {
        return false;
    }
    if (target->getSet() != datum->getSet()) {
        // The tree shows the pointer that forbids and has no word for why
        Gui::getMainWindow()->showMessage(
            QObject::tr("%1 is of another part than %2: a target and its datum are of one part")
                .arg(QString::fromUtf8(target->label().c_str()), Gui::TreeItemText::of(*this)),
            5000);
        return false;
    }
    return target->getDatum() != datum && !datum->isFreezed() && !target->isFreezed();
}

bool ViewProviderCallout::canDragAndDropObject(App::DocumentObject* obj) const
{
    (void)obj;
    return false;
}

void ViewProviderCallout::dropObject(App::DocumentObject* obj)
{
    moveDropped(obj, freecad_cast<PMI::Datum*>(getObject()));
}

void ViewProviderCallout::moveDropped(App::DocumentObject* obj, const PMI::Datum* datum)
{
    // Asked for each line dropped: the first does it for all, so that they
    // come in the order of their numbers, and are of one new datum
    std::vector<App::DocumentObject*> all;
    for (auto& line : Gui::TreeWidget::getDroppedLines()) {
        auto target = freecad_cast<PMI::DatumTarget*>(line.vp->getObject());
        if (target && std::find(all.begin(), all.end(), target) == all.end()) {
            all.push_back(target);
        }
    }
    if (all.empty()) {
        all.push_back(obj);
    }
    if (all.front() != obj) {
        return;
    }
    std::string names;
    for (auto one : all) {
        names += (names.empty() ? "" : ", ") + one->getFullName(true);
    }
    const App::DocumentObjectT first(obj);
    Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
    Gui::Command::doCommand(Gui::Command::Doc, "PMI.moveTargets([%s], %s)", names.c_str(),
                            datum ? datum->getFullName(true).c_str() : "None");
    Gui::Command::doCommand(Gui::Command::Doc, "%s.recompute()",
                            first.getDocumentPython().c_str());
    QStringList now;
    for (auto one : all) {
        now << QString::fromUtf8(static_cast<PMI::DatumTarget*>(one)->label().c_str());
    }
    TaskDlgCallout::nextTargetChanged(obj->getDocument());
    Gui::getMainWindow()->showMessage(
        QObject::tr("Datum targets moved: now %1").arg(now.join(QStringLiteral(", "))), 8000);
}

void ViewProviderCallout::onChanged(const App::Property* prop)
{
    if (prop == &Color || prop == &LineWidth) {
        refresh();
    }
    ViewProviderDocumentObject::onChanged(prop);
    if (prop == &Visibility) {
        // Where a PMI view is active its layer says what shows
        refilter();
    }
}

bool ViewProviderCallout::isShow() const
{
    const int seen = ViewProviderView::seen(getObject());
    return seen < 0 ? ViewProviderDocumentObject::isShow() : seen > 0;
}

void ViewProviderCallout::show()
{
    // User2: called because Visibility changed, which is the document's
    if (Visibility.testStatus(App::Property::User2) || !ViewProviderView::see(getObject(), true)) {
        ViewProviderDocumentObject::show();
    }
}

void ViewProviderCallout::hide()
{
    if (Visibility.testStatus(App::Property::User2) || !ViewProviderView::see(getObject(), false)) {
        ViewProviderDocumentObject::hide();
    }
}

bool ViewProviderCallout::iconMouseEvent(QMouseEvent* event, const QByteArray& tag)
{
    // The tree would set Visibility by itself
    if (tag == Gui::treeVisibilityIconTag() && event->button() == Qt::LeftButton
        && !(event->modifiers() & Qt::AltModifier) && ViewProviderView::seen(getObject()) >= 0) {
        ViewProviderView::see(getObject(), !isShow());
        return true;
    }
    return ViewProviderDocumentObject::iconMouseEvent(event, tag);
}

void ViewProviderCallout::beforeDelete()
{
    // The views it stands under list it no more. None of their properties
    // says so: told once it is gone
    if (auto callout = freecad_cast<PMI::Callout*>(getObject())) {
        App::DocumentObjectT set(callout->getSet());
        QTimer::singleShot(0, qApp, [set]() {
            ViewProviderView::regroup(freecad_cast<PMI::AnnotationSet*>(set.getObject()));
        });
    }
    ViewProviderDocumentObject::beforeDelete();
}

const char* ViewProviderCallout::iconName(const App::DocumentObject* obj)
{
    if (obj && obj->isDerivedFrom<PMI::GeometricTolerance>()) {
        return "PMI_GeometricTolerance";
    }
    if (obj && obj->isDerivedFrom<PMI::Datum>()) {
        return "PMI_Datum";
    }
    if (obj && obj->isDerivedFrom<PMI::DatumTarget>()) {
        return "PMI_DatumTarget";
    }
    if (obj && obj->isDerivedFrom<PMI::Dimension>()) {
        return "PMI_Dimension";
    }
    return "PMI_Note";
}

QIcon ViewProviderCallout::getIcon() const
{
    return mergeOverlayIcons(Gui::BitmapFactory().pixmap(iconName(getObject())));
}

namespace
{
bool madeNext = false;
/// The next panel opened waits for a pick at once (reattach())
bool pickNext = false;
}

bool ViewProviderCallout::setEdit(int ModNum)
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    if (ModNum != ViewProvider::Default || !callout) {
        return ViewProviderDocumentObject::setEdit(ModNum);
    }
    if (auto dlg = Gui::Control().activeDialog()) {
        // Its own panel, still up: shown. Another annotation's is not this
        // one's -- the edit is refused, as with any other dialog open
        auto mine = qobject_cast<TaskDlgCallout*>(dlg);
        if (mine && (mine->object() == callout || mine->host() == callout)) {
            mine->setObject(callout);
            Gui::Control().showDialog(dlg);
            if (pickNext) {
                mine->startPick();
            }
            return true;
        }
        return false;
    }
    auto dlg = new TaskDlgCallout(callout, std::exchange(madeNext, false));
    Gui::Control().showDialog(dlg);
    if (pickNext) {
        dlg->startPick();
    }
    return true;
}

bool ViewProviderCallout::reattach()
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (mine && mine->object() == getObject()) {
        // Its panel is up already
        mine->startPick();
        return true;
    }
    pickNext = true;
    const bool opened = doubleClicked();
    pickNext = false;
    return opened;
}

void ViewProviderCallout::redraw(App::DocumentObject* obj)
{
    auto callout = freecad_cast<PMI::Callout*>(obj);
    if (!callout || !callout->getDocument()) {
        return;
    }
    // Itself first; then those stacked under it, directly or under one of
    // those, each after the one it is under
    callout->recomputeFeature();
    auto depth = [](const PMI::Callout* c) {
        int steps = 0;
        for (auto above = c->attachedParent(); above && steps < 64;
             above = above->attachedParent()) {
            ++steps;
        }
        return steps;
    };
    std::vector<std::pair<int, PMI::Callout*>> under;
    for (auto other : callout->getInListEx(true)) {
        auto stacked = freecad_cast<PMI::Callout*>(other);
        if (stacked && stacked != callout) {
            under.emplace_back(depth(stacked), stacked);
        }
    }
    std::stable_sort(under.begin(), under.end(), [](const auto& a, const auto& b) {
        return a.first < b.first;
    });
    for (auto& [steps, stacked] : under) {
        (void)steps;
        stacked->recomputeFeature();
    }
}

void ViewProviderCallout::editAsMade(bool made)
{
    madeNext = made;
}

bool ViewProviderCallout::doubleClicked()
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    if (!callout || !callout->isAttachedToDocument()) {
        return false;
    }
    if (auto dlg = Gui::Control().activeDialog()) {
        // The edit up is taken as with OK, and this one opens once its panel
        // is gone
        auto goOn = [dlg, callout] {
            Gui::Control().accept(dlg->owner());
            App::DocumentObjectT next(callout);
            const bool pick = pickNext;
            QTimer::singleShot(0, qApp, [next, pick]() {
                auto vp = freecad_cast<ViewProviderCallout*>(
                    Gui::Application::Instance->getViewProvider(next.getObject()));
                if (vp && !Gui::Control().activeDialog()) {
                    pick ? vp->reattach() : vp->doubleClicked();
                }
            });
            return true;
        };
        auto mine = qobject_cast<TaskDlgCallout*>(dlg);
        if (qobject_cast<TaskDlgClip*>(dlg)) {
            return goOn();
        }
        if (!mine) {
            // A panel of something else is up: it stays, with what is in it
            return false;
        }
        auto host = mine->host();
        if (mine->object() != callout && host
            && host->getDocument() == callout->getDocument()) {
            // From one annotation to the next: the panel goes on to it
            mine->setObject(callout);
            if (pickNext) {
                mine->startPick();
            }
            return true;
        }
        if (mine->object() == callout && mine->host() != callout) {
            // The one it shows already, gone on to from another (a click
            // before the double click did it)
            return true;
        }
        if (mine->object() != callout) {
            // One of another document
            return goOn();
        }
    }
    const char* doc = callout->getDocument()->getName();
    Gui::Command::doCommand(Gui::Command::Gui,
                            "Gui.getDocument('%s').setEdit(App.getDocument('%s').getObject('%s'))",
                            doc,
                            doc,
                            callout->getNameInDocument());
    return true;
}

void ViewProviderCallout::unsetEdit(int ModNum)
{
    _drag = Drag();
    if (ModNum == ViewProvider::Default) {
        // Ended from elsewhere than its panel's buttons (End edit): what the
        // panel changed is kept, one undo step
        auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
        if (mine && mine->host() == getObject()) {
            if (auto other = shown()) {
                other->letGo();
            }
            mine->keep();
        }
        Gui::Control().closeEditDialogLater(this);
        return;
    }
    ViewProviderDocumentObject::unsetEdit(ModNum);
}

PMI::Callout* ViewProviderCallout::placedBy(PMI::Callout* callout)
{
    for (int i = 0; i < 64; ++i) {
        auto above = callout->attachedParent();
        if (!above) {
            double below = 0.0;
            above = callout->composedUnder(callout->TextHeight.getValue(), below);
        }
        if (!above || above == callout) {
            break;
        }
        callout = above;
    }
    return callout;
}

namespace
{
/// Where the view has what is under \a node, its own space in the view's, at
/// each place it shows it: by itself and through every link to its part. With
/// \a hidden also where it does not show it, the part itself hidden behind a
/// link among them
std::vector<SbMatrix> spacesOf(const Gui::ViewerContext* viewer, SoNode* node, bool hidden = false)
{
    SoSearchAction search;
    search.setNode(node);
    search.setInterest(SoSearchAction::ALL);
    search.setSearchingAll(hidden);
    search.apply(viewer->getSceneGraph());
    std::vector<SbMatrix> spaces;
    const SoPathList& paths = search.getPaths();
    for (int i = 0; i < paths.getLength(); ++i) {
        SoGetMatrixAction matrix(viewer->getViewportRegion());
        matrix.apply(paths[i]);
        spaces.push_back(matrix.getMatrix());
    }
    return spaces;
}

Base::Placement toPlacement(const SbMatrix& matrix)
{
    return Base::Placement(Gui::ViewProvider::convert(matrix));
}
}  // namespace

Base::Vector3d ViewProviderCallout::readerNow(const Base::Placement* seen) const
{
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    auto view = callout ? ViewProviderView::active(callout->getDocument()) : nullptr;
    gp_Ax3 frame;
    if (view && view->getSet() == callout->getSet()) {
        frame = view->frame();
    }
    else if (!presentView(frame, seen)) {
        return Base::Vector3d();
    }
    const gp_Dir z = frame.Direction();
    return Base::Vector3d(z.X(), z.Y(), z.Z());
}

bool ViewProviderCallout::seenIn(const Gui::ViewerContext* viewer, Base::Placement& space) const
{
    std::vector<Base::Placement> spaces;
    for (const auto& matrix : spacesOf(viewer, getRoot())) {
        spaces.push_back(toPlacement(matrix));
    }
    if (spaces.empty()) {
        // Shown nowhere: where it would be
        const auto all = spacesOf(viewer, getRoot(), true);
        if (all.empty()) {
            return false;
        }
        space = toPlacement(all.front());
        return true;
    }
    auto take = [&](const Base::Placement& wanted) {
        for (const auto& one : spaces) {
            if (one.isSame(wanted, 1e-4)) {
                space = one;
                return true;
            }
        }
        return false;
    };
    // The one it was pressed at last, or made at
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (mine && mine->seenAt() && take(*mine->seenAt())) {
        return true;
    }
    // The one the edit was opened through
    auto host = mine ? mine->host() : nullptr;
    auto gdoc = host ? Gui::Application::Instance->getDocument(host->getDocument()) : nullptr;
    if (gdoc && gdoc->isEditingObject(host)
        && take(Base::Placement(gdoc->getEditingTransform()))) {
        return true;
    }
    // Nothing says it: as for a PMI view, else the first there is
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    auto set = callout ? callout->getSet() : nullptr;
    auto part = set ? set->Part.getValue() : nullptr;
    Base::Placement seen;
    if (gdoc && part && ViewProviderView::whereSeen(gdoc->getActiveView(), part, seen)
        && take(seen)) {
        return true;
    }
    space = spaces.front();
    return true;
}

bool ViewProviderCallout::presentView(gp_Ax3& frame, const Base::Placement* seen) const
{
    // The view the panel's edit is in: of the annotation it was opened on
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    auto host = mine ? Gui::Application::Instance->getViewProvider(mine->host()) : nullptr;
    auto viewer = dynamic_cast<Gui::View3DInventorViewer*>(host ? host->getEditViewer()
                                                                : getEditViewer());
    if (!viewer) {
        // The panel is made before the edit has its view: the one in front
        auto gdoc = getDocument();
        auto mdi = gdoc ? qobject_cast<Gui::View3DInventor*>(gdoc->getActiveView()) : nullptr;
        viewer = mdi ? mdi->getViewer() : nullptr;
    }
    Base::Placement space;
    if (viewer && seen) {
        space = *seen;
    }
    else if (!viewer || !seenIn(viewer, space)) {
        return false;
    }
    const SbRotation camera = viewer->getCameraOrientation();
    const Base::Rotation back = space.getRotation().inverse();
    auto axis = [&](float x, float y, float z) {
        SbVec3f v;
        camera.multVec(SbVec3f(x, y, z), v);
        const Base::Vector3d d = back.multVec(Base::Vector3d(v[0], v[1], v[2]));
        return gp_Dir(d.x, d.y, d.z);
    };
    frame = gp_Ax3(gp_Pnt(), axis(0, 0, 1), axis(1, 0, 0));
    return true;
}

bool ViewProviderCallout::mouseButtonPressed(int button, bool pressed, const SbVec2s& cursorPos,
                                             const Gui::ViewerContext* viewer)
{
    if (button == 1 && pressed) {
        if (auto next = pressedOther(cursorPos, viewer)) {
            // Taken at once, and dragged if the pointer goes on from here.
            // The view's own click does not come, so it is selected here
            const App::SubObjectT lit = Gui::Selection().getPreselection().Object;
            const bool known = lit.getSubObject() == next->getObject();
            Gui::Selection().clearSelection();
            if (known) {
                Gui::Selection().addSelection(lit.getDocumentName().c_str(),
                                              lit.getObjectName().c_str(),
                                              lit.getSubNameNoElement().c_str());
            }
            if (auto dlg = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog())) {
                dlg->setObject(freecad_cast<PMI::Callout*>(next->getObject()));
            }
            return next->mouseButtonPressed(button, pressed, cursorPos, viewer);
        }
    }
    if (auto other = shown()) {
        return other->mouseButtonPressed(button, pressed, cursorPos, viewer);
    }
    if (button == 2 && pressed && viewer && viewer->isEditing() && !_drag.pressed) {
        // The right button is the menu's -- Reattach is in it -- and a view
        // opens its menu only where no edit has the pointer (mouseMove())
        const_cast<Gui::ViewerContext*>(viewer)->setEditing(false);
    }
    if (button != 1) {
        return false;
    }
    if (!pressed) {
        const Drag was = _drag;
        const bool moved = endDrag();
        if (was.pressed && !was.moving) {
            clicked(was.lit, was.toggles);
            // Taken: a release nobody took is a click on nothing, for which
            // the view clears the selection
            return true;
        }
        return moved;
    }
    _drag = Drag();
    auto callout = freecad_cast<PMI::Callout*>(getObject());
    // On its own strokes only: anywhere else the view turns, picks, as ever
    Base::Placement space;
    if (!callout || !grips(cursorPos, viewer, &space)) {
        return false;
    }
    auto moved = placedBy(callout);
    if (auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog())) {
        mine->setSeenAt(space);
    }
    try {
        _drag.plane = moved->Plane.getValue();
        _drag.world = space * _drag.plane;
        _drag.toObject = space.getRotation().inverse();
        _drag.from = Base::convertTo<Base::Vector3d>(
            viewer->getPointOnXYPlaneOfPlacement(cursorPos, _drag.world));
    }
    catch (const Base::Exception&) {
        // Its plane seen edge on: the pointer is on no point of it
        return false;
    }
    _drag.lit = Gui::Selection().getPreselection().Object;
    if (_drag.lit.getSubObject() != callout) {
        // Not lit, with the lighting switched off: by the way through its part
        _drag.lit = pathTo(callout);
    }
    _drag.toggles = QApplication::keyboardModifiers() & Qt::ControlModifier;
    _drag.moved = App::DocumentObjectT(moved);
    _drag.at = cursorPos;
    _drag.pressed = true;
    // From the press, not from the first move: a click's release is taken by
    // the selection just the same. The view is given const here, as to every
    // view provider; it is the one the press came through
    _drag.selection = std::make_shared<SelectionOff>(const_cast<Gui::ViewerContext*>(viewer));
    return true;
}

ViewProviderCallout::SelectionOff::SelectionOff(Gui::ViewerContext* viewer)
    : _viewer(viewer)
    , _alive(viewer->lifetime())
    , _was(viewer->isSelectionEnabled())
{
    if (_was) {
        _viewer->setSelectionEnabled(false);
    }
}

ViewProviderCallout::SelectionOff::~SelectionOff()
{
    if (_was && !_alive.expired()) {
        _viewer->setSelectionEnabled(true);
    }
}

App::SubObjectT ViewProviderCallout::pathTo(const App::DocumentObject* obj)
{
    const auto parents = obj->getParents();
    return parents.empty()
        ? App::SubObjectT(obj, "")
        : App::SubObjectT(parents.front().first, parents.front().second.c_str());
}

void ViewProviderCallout::select(const App::DocumentObject* obj)
{
    clicked(pathTo(obj), false);
}

bool ViewProviderCallout::acceptDeletionInEdit(const App::DocumentObject* obj)
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (!mine || mine->host() != getObject()) {
        return false;
    }
    const bool accepted = obj && obj->isDerivedFrom<PMI::Callout>()
        && obj->getDocument() == getObject()->getDocument();
    // Refused or not, Delete closes the panel's undo step
    mine->stepEnds(accepted);
    return accepted;
}

void ViewProviderCallout::makeWayForDeletion(const std::vector<App::DocumentObject*>& objs)
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (mine && mine->host() == getObject()) {
        mine->makeWay(objs);
    }
}

bool ViewProviderCallout::onDelete(const std::vector<std::string>& subs)
{
    // By the panel that is up now: Cancel in it brings this one back
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    auto host = mine ? mine->host() : nullptr;
    if (host && getObject() && host->getDocument() == getObject()->getDocument()) {
        mine->takeStep();
    }
    return ViewProviderDocumentObject::onDelete(subs);
}

void ViewProviderCallout::clicked(const App::SubObjectT& lit, bool toggles)
{
    if (!lit.getSubObject()) {
        return;
    }
    const std::string doc = lit.getDocumentName();
    const std::string obj = lit.getObjectName();
    const std::string sub = lit.getSubNameNoElement();
    auto& selection = Gui::Selection();
    const bool selected =
        selection.isSelected(doc.c_str(), obj.c_str(), sub.c_str(), Gui::ResolveMode::NoResolve);
    if (toggles && selected) {
        selection.rmvSelection(doc.c_str(), obj.c_str(), sub.c_str());
        return;
    }
    if (!toggles) {
        if (selected && selection.getCompleteSelection(Gui::ResolveMode::NoResolve).size() == 1) {
            // The press on it selected it, as another one than the panel's
            return;
        }
        selection.clearSelection();
    }
    selection.addSelection(doc.c_str(), obj.c_str(), sub.c_str());
}

bool ViewProviderCallout::isEditingPickSelectable(const std::string& subname) const
{
    (void)subname;
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    return !mine || mine->host() != getObject() || !mine->isPicking();
}

bool ViewProviderCallout::endDrag()
{
    const bool moved = _drag.moving;
    _drag = Drag();
    if (moved) {
        // Its automatic position is off now: the panel says so
        if (auto dlg = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog())) {
            dlg->refill();
        }
    }
    return moved;
}

bool ViewProviderCallout::grips(const SbVec2s& cursorPos, const Gui::ViewerContext* viewer,
                                Base::Placement* space) const
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    // Waiting for a pick the press is for what lies under it
    return mine && mine->object() == getObject() && !mine->isPicking()
        && isUnder(cursorPos, viewer, space);
}

bool ViewProviderCallout::isUnder(const SbVec2s& cursorPos, const Gui::ViewerContext* viewer,
                                  Base::Placement* space) const
{
    auto camera = viewer ? viewer->getCamera() : nullptr;
    if (!camera) {
        return false;
    }
    // Not ViewerContext::getPointOnRay(), which looks at one place only, and
    // at the hidden part itself first
    // Every move of the pointer asks, more than once: the scene is gone
    // through again only when something in it has changed
    auto scene = viewer->getSceneGraph();
    if (_shownIn != scene || _shownId != scene->getNodeId()) {
        _shownAt = spacesOf(viewer, getRoot());
        _shownIn = scene;
        _shownId = scene->getNodeId();
    }
    const auto& spaces = _shownAt;
    if (spaces.empty()) {
        return false;
    }
    Gui::CoinPtr<SoSeparator> root(new SoSeparator);
    root->addChild(camera);
    for (const auto& matrix : spaces) {
        auto place = new SoSeparator;
        auto transform = new SoTransform;
        transform->setMatrix(matrix);
        place->addChild(transform);
        place->addChild(getRoot());
        root->addChild(place);
    }
    SoRayPickAction pick(viewer->getViewportRegion());
    pick.setPoint(cursorPos);
    pick.setRadius(viewer->getPickRadius());
    pick.apply(root);
    auto hit = pick.getPickedPoint();
    if (!hit) {
        return false;
    }
    if (space) {
        *space = toPlacement(spaces[hit->getPath()->getIndex(1) - 1]);
    }
    return true;
}

ViewProviderCallout* ViewProviderCallout::pressedOther(const SbVec2s& cursorPos,
                                                       const Gui::ViewerContext* viewer) const
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (!viewer || !mine || mine->host() != getObject() || !mine->object() || mine->isPicking()
        || (QApplication::keyboardModifiers() & (Qt::ControlModifier | Qt::ShiftModifier))) {
        return nullptr;
    }
    auto now = freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(mine->object()));
    if (now && now->grips(cursorPos, viewer)) {
        return nullptr;
    }
    auto lit =
        freecad_cast<PMI::Callout*>(Gui::Selection().getPreselection().Object.getSubObject());
    if (lit && lit != mine->object() && lit->getDocument() == getObject()->getDocument()) {
        return freecad_cast<ViewProviderCallout*>(
            Gui::Application::Instance->getViewProvider(lit));
    }
    if (now != this && isUnder(cursorPos, viewer)) {
        return const_cast<ViewProviderCallout*>(this);
    }
    return nullptr;
}

ViewProviderCallout* ViewProviderCallout::shown() const
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (!mine || !mine->object() || mine->host() != getObject()
        || mine->object() == getObject()) {
        return nullptr;
    }
    return freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(mine->object()));
}

void ViewProviderCallout::letGo()
{
    _drag = Drag();
    setHovered(false);
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    auto host = mine ? Gui::Application::Instance->getViewProvider(mine->host()) : nullptr;
    auto viewer = host ? host->getEditViewer() : nullptr;
    if (viewer && viewer->isEditing()) {
        viewer->setEditing(false);
    }
}

void ViewProviderCallout::unsetEditViewer(Gui::ViewerContext* viewer)
{
    // The edit over, or taken by another view, in the middle of a drag: the
    // drag is over too
    if (auto other = shown()) {
        other->letGo();
    }
    _drag = Drag();
    setHovered(false);
    if (viewer && viewer->isEditing()) {
        viewer->setEditing(false);
    }
    ViewProviderDocumentObject::unsetEditViewer(viewer);
}

bool ViewProviderCallout::mouseMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer)
{
    if (!viewer) {
        return false;
    }
    if (auto other = shown()) {
        return other->mouseMove(cursorPos, viewer);
    }
    if (!_drag.pressed) {
        // The pointer's shape says where a press takes it. The view is told
        // that the edit has the pointer there and nowhere else: a navigation
        // style whose left drag turns the view (Gesture) leaves that press to
        // the edit, and turns the view as ever beside the strokes
        if (viewer->mouseButtons() == Qt::NoButton) {
            const bool on = grips(cursorPos, viewer);
            // So does a press on another one, which it takes to the panel
            auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
            auto host = mine ? freecad_cast<ViewProviderCallout*>(
                            Gui::Application::Instance->getViewProvider(mine->host()))
                             : nullptr;
            auto next = host && !on ? host->pressedOther(cursorPos, viewer) : nullptr;
            const bool takes = on || next;
            if (takes != viewer->isEditing()) {
                viewer->setEditing(takes);
                if (takes) {
                    viewer->setEditingCursor(QCursor(Qt::SizeAllCursor));
                }
            }
            // and it is lit there, in the colour of what the pointer is over,
            // by the view or else by itself
            setHovered(on);
            if (host && host != this) {
                host->setHovered(next == host);
            }
        }
        return false;
    }
    if (!(viewer->mouseButtons() & Qt::LeftButton)) {
        // The button is up and its release never came: let go outside the
        // view, or taken by something on the way. The drag ends here
        endDrag();
        return false;
    }
    const bool starts = !_drag.moving;
    if (starts) {
        // A click is no drag: as far first as anywhere else. The view counts
        // the screen's pixels
        const SbVec2s by = cursorPos - _drag.at;
        if (std::abs(by[0]) + std::abs(by[1])
            < QApplication::startDragDistance() * qApp->devicePixelRatio()) {
            return true;
        }
        _drag.moving = true;
    }
    auto moved = freecad_cast<PMI::Callout*>(_drag.moved.getObject());
    if (!moved) {
        _drag = Drag();
        return false;
    }
    if (starts && moved == getObject() && moved->UseImported.getValue()) {
        // Drawn as its file drew it, which stays where the file put it: moved,
        // it is drawn from what it says. Its own drawing has its plane's
        // origin elsewhere than the file's graphic had (a corner of its frame,
        // where a file gives the middle of all it draws), so it would jump as
        // the drag starts: it is put with the middle of its text under the
        // pointer first, where the file's was pressed, and goes on from there
        moved->UseImported.setValue(false);
        redraw(moved);
        const auto& text = moved->UprightAt.getValues();
        if (!text.empty()) {
            Base::Vector3d by;
            _drag.world.inverse().multVec(_drag.from, by);
            by -= text.front();
            by.z = 0.0;
            const Base::Placement shift(by, Base::Rotation());
            _drag.plane = _drag.plane * shift;
            _drag.world = _drag.world * shift;
        }
    }
    try {
        const Base::Vector3d to = Base::convertTo<Base::Vector3d>(
            viewer->getPointOnXYPlaneOfPlacement(cursorPos, _drag.world));
        Base::Placement plane = _drag.plane;
        // Along the plane and nothing else: what the view's numbers leave of
        // a step off it is taken out
        Base::Vector3d by = _drag.toObject.multVec(to - _drag.from);
        const Base::Vector3d normal = plane.getRotation().multVec(Base::Vector3d(0, 0, 1));
        by -= normal * by.Dot(normal);
        plane.setPosition(plane.getPosition() + by);
        // Set by hand: PMI::Callout takes its automatic position off itself
        moved->Plane.setValue(plane);
        redraw(moved);
    }
    catch (const Base::Exception&) {
    }
    return true;
}

// ---- ViewProviderFeature ----

PROPERTY_SOURCE(PMIGui::ViewProviderFeature, Gui::ViewProviderDocumentObject)

ViewProviderFeature::ViewProviderFeature()
{
    _drawing.setColor(0.2f, 0.5f, 0.25f);
    _drawing.setDashed(true);
}

ViewProviderFeature::~ViewProviderFeature() = default;

void ViewProviderFeature::attach(App::DocumentObject* obj)
{
    ViewProviderDocumentObject::attach(obj);
    addDisplayMaskMode(_drawing.root(), "Construction");
    refresh();
}

std::vector<std::string> ViewProviderFeature::getDisplayModes() const
{
    return {"Construction"};
}

void ViewProviderFeature::setDisplayMode(const char* mode)
{
    setDisplayMaskMode("Construction");
    ViewProviderDocumentObject::setDisplayMode(mode);
}

void ViewProviderFeature::refresh()
{
    auto feat = freecad_cast<PMI::TolerancedFeature*>(getObject());
    if (!feat) {
        return;
    }
    // The faces are the part's, drawn by it; what is derived is drawn here
    _drawing.set(constructionOf(feat->reference()));
}

void ViewProviderFeature::updateData(const App::Property* prop)
{
    auto feat = freecad_cast<PMI::TolerancedFeature*>(getObject());
    if (feat && (prop == &feat->Shape || prop == &feat->Kind)) {
        refresh();
    }
    ViewProviderDocumentObject::updateData(prop);
}

QIcon ViewProviderFeature::getIcon() const
{
    return mergeOverlayIcons(Gui::BitmapFactory().pixmap("PMI_Feature"));
}

// ---- ViewProviderAnnotationSet ----

PROPERTY_SOURCE(PMIGui::ViewProviderAnnotationSet, Gui::ViewProviderDocumentObjectGroup)

ViewProviderAnnotationSet::ViewProviderAnnotationSet() = default;

namespace
{
/// Whether \a obj is an annotation of \a set that a PMI view of it shows
bool inSomeView(const App::DocumentObject* obj, const App::DocumentObject* set)
{
    auto callout = freecad_cast<const PMI::Callout*>(obj);
    if (!callout || callout->getSet() != set) {
        return false;
    }
    for (auto view : callout->Views.getValues()) {
        auto pmi = freecad_cast<PMI::View*>(view);
        if (pmi && pmi->getSet() == set) {
            return true;
        }
    }
    return false;
}

/// Whether \a obj is a target of a datum of \a set, whose line it stands under
bool underDatum(const App::DocumentObject* obj, const App::DocumentObject* set)
{
    auto target = freecad_cast<const PMI::DatumTarget*>(obj);
    auto datum = target && target->getSet() == set ? target->getDatum() : nullptr;
    return datum && datum->getSet() == set;
}
}  // namespace

std::vector<App::DocumentObject*> ViewProviderAnnotationSet::claimChildren() const
{
    auto children = ViewProviderDocumentObjectGroup::claimChildren();
    auto set = getObject();
    children.erase(std::remove_if(children.begin(), children.end(),
                                  [set](const App::DocumentObject* obj) {
                                      return inSomeView(obj, set) || underDatum(obj, set);
                                  }),
                   children.end());
    return children;
}

bool ViewProviderAnnotationSet::canDropObject(App::DocumentObject* obj) const
{
    return inSomeView(obj, getObject()) || underDatum(obj, getObject())
        || ViewProviderDocumentObjectGroup::canDropObject(obj);
}

bool ViewProviderAnnotationSet::canDragAndDropObject(App::DocumentObject* obj) const
{
    return !inSomeView(obj, getObject()) && !underDatum(obj, getObject())
        && ViewProviderDocumentObjectGroup::canDragAndDropObject(obj);
}

std::string ViewProviderAnnotationSet::dropObjectEx(App::DocumentObject* obj,
                                                    App::DocumentObject* owner,
                                                    const char* subname,
                                                    const std::vector<std::string>& elements)
{
    auto callout = freecad_cast<PMI::Callout*>(obj);
    if (!callout || callout->getSet() != getObject()) {
        return ViewProviderDocumentObjectGroup::dropObjectEx(obj, owner, subname, elements);
    }
    // A target out of its datum: of a new one, as none is without (1387)
    if (underDatum(obj, getObject())) {
        ViewProviderCallout::moveDropped(obj, nullptr);
        return {};
    }
    // Two lines of one dragged: with the first it left both views
    if (inSomeView(obj, getObject())) {
        leaveViews(obj);
    }
    return {};
}

void ViewProviderAnnotationSet::leaveViews(App::DocumentObject* obj)
{
    Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
    // Which lines are dragged the tree says: with those under two
    // views selected it leaves both, so what was done is said
    QStringList left;
    for (auto view : ViewProviderView::draggedFrom(obj)) {
        Gui::Command::doCommand(Gui::Command::Doc, "PMI.hide(%s, [%s])",
                                view->getFullName(true).c_str(), obj->getFullName(true).c_str());
        left << QString::fromUtf8(view->Label.getValue());
    }
    Gui::getMainWindow()->showMessage(
        left.isEmpty() ? QObject::tr("%1 stays in its PMI views: select its line under one of them "
                                     "and drag that")
                             .arg(QString::fromUtf8(obj->Label.getValue()))
                       : QObject::tr("%1 is no longer in: %2")
                             .arg(QString::fromUtf8(obj->Label.getValue()),
                                  left.join(QStringLiteral(", "))),
        8000);
}

QIcon ViewProviderAnnotationSet::getIcon() const
{
    return mergeOverlayIcons(Gui::BitmapFactory().pixmap("PMI_AnnotationSet"));
}
