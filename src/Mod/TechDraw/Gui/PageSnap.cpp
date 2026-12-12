// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <QGraphicsItem>
#include <QGraphicsScene>

#include <App/Application.h>
#include <App/Document.h>
#include <Gui/Selection.h>
#include <Mod/TechDraw/App/CosmeticVertex.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/Geometry.h>

#include "PagePick.h"
#include "PageSnap.h"
#include "QGIViewPart.h"
#include "QGSPage.h"
#include "Rez.h"

using namespace TechDrawGui;
using DU = TechDraw::DrawUtil;

QGIViewPart* PageSnap::viewAt(QGraphicsScene* scene, const QPointF& scenePos)
{
    if (!scene) {
        return nullptr;
    }
    // topmost first; the first item that is, or is inside, a view of a
    // part names it -- the innermost such view, so a projection group's
    // own view and not the group
    for (QGraphicsItem* item : scene->items(scenePos)) {
        for (QGraphicsItem* it = item; it; it = it->parentItem()) {
            if (auto view = dynamic_cast<QGIViewPart*>(it)) {
                return view;
            }
        }
    }
    return nullptr;
}

namespace
{

/// the view of a part on this page that the preselection names, and the
/// element it names ("Vertex3", "Edge5"), or null
QGIViewPart* preselected(QGraphicsScene* scene, std::string& sub)
{
    auto page = dynamic_cast<QGSPage*>(scene);
    const Gui::SelectionChanges& pre = Gui::Selection().getPreselection();
    if (!page || !pre.pDocName || !pre.pObjectName || !pre.pSubName || !*pre.pSubName) {
        return nullptr;
    }
    App::Document* doc = App::GetApplication().getDocument(pre.pDocName);
    App::DocumentObject* obj = doc ? doc->getObject(pre.pObjectName) : nullptr;
    if (!obj || !obj->isDerivedFrom<TechDraw::DrawViewPart>()) {
        return nullptr;
    }
    auto view = dynamic_cast<QGIViewPart*>(page->findQViewForDocObj(obj));
    if (!view) {
        return nullptr;
    }
    sub = pre.pSubName;
    return view;
}

/// whether the element the preselection names is under the pointer: a
/// preselection outlives its item's hover when the item is hidden (a view
/// no longer aimed at hides its dots, and no hover-leave comes), and a
/// click elsewhere must not snap to it
// Whether the highlighted element is under the pointer: overlapping the
// pixel \a reach where one is given -- the page hovers what a pixel's
// square overlaps, so a mark highlighted from a pixel whose corner is just
// off it was not "under" the click, and the point went in at the click
// (register 427, dell's Linux run) -- else holding \a scenePos.
bool preselectionUnder(QGraphicsScene* scene, const QPointF& scenePos, const QRectF& reach)
{
    const Gui::SelectionChanges& pre = Gui::Selection().getPreselection();
    if (!pre.pDocName || !pre.pObjectName || !pre.pSubName) {
        return false;
    }
    const QList<QGraphicsItem*> under = reach.isValid()
        ? scene->items(reach, Qt::IntersectsItemShape)
        : scene->items(scenePos);
    for (QGraphicsItem* item : under) {
        std::string doc, obj, sub;
        if (item->isVisible() && QGIView::selectionNameOf(item, doc, obj, sub)
            && doc == pre.pDocName && obj == pre.pObjectName && sub == pre.pSubName) {
            return true;
        }
    }
    return false;
}

Base::Vector3d geomOf(QGIViewPart* item, const QPointF& scenePos)
{
    const QPointF local = item->mapFromScene(scenePos);
    return Base::Vector3d(Rez::appX(local.x()), Rez::appX(local.y()), 0.0);
}

QPointF sceneOf(QGIViewPart* item, const Base::Vector3d& geom)
{
    return item->mapToScene(QPointF(Rez::guiX(geom.x), Rez::guiX(geom.y)));
}

}  // namespace

PageSnap::Target PageSnap::resolve(QGraphicsScene* scene, const QPointF& scenePos, bool free,
                                   QGIViewPart* only, const QRectF& reach)
{
    Target target;
    if (!free && preselectionUnder(scene, scenePos, reach)) {
        std::string sub;
        QGIViewPart* item = preselected(scene, sub);
        auto view = item ? dynamic_cast<TechDraw::DrawViewPart*>(item->getViewObject()) : nullptr;
        if (view && (!only || item == only)) {
            const std::string type = DU::getGeomTypeFromName(sub);
            const int index = DU::getIndexFromName(sub);
            if (type == "Vertex") {
                // a centre mark is a vertex of the view as well
                const std::vector<TechDraw::VertexPtr> vertexes = view->getVertexGeometry();
                if (index >= 0 && index < (int)vertexes.size() && vertexes[index]) {
                    target.kind = Kind::Vertex;
                    target.view = view;
                    target.item = item;
                    target.geom = vertexes[index]->point();
                    target.scenePos = sceneOf(item, target.geom);
                    return target;
                }
            }
            else if (type == "Edge") {
                TechDraw::BaseGeomPtr edge = view->getGeomByIndex(index);
                if (edge) {
                    target.kind = Kind::Edge;
                    target.view = view;
                    target.item = item;
                    target.geom = edge->nearPoint(geomOf(item, scenePos));
                    target.geom.z = 0.0;
                    target.scenePos = sceneOf(item, target.geom);
                    return target;
                }
            }
        }
    }
    QGIViewPart* item = only ? only : viewAt(scene, scenePos);
    auto view = item ? dynamic_cast<TechDraw::DrawViewPart*>(item->getViewObject()) : nullptr;
    if (!view) {
        return target;
    }
    target.kind = Kind::Free;
    target.view = view;
    target.item = item;
    target.geom = geomOf(item, scenePos);
    target.scenePos = scenePos;
    return target;
}

QGraphicsItem* PageSnap::elementAt(QGraphicsScene* scene, const QPointF& scenePos,
                                   QGIViewPart* view, const QGraphicsItem* exclude)
{
    if (!scene || !view) {
        return nullptr;
    }
    constexpr int vertexType = QGraphicsItem::UserType + 105;  // QGIVertex, QGICMark
    constexpr int edgeType = QGraphicsItem::UserType + 103;    // QGIEdge
    QList<QGraphicsItem*> found;
    for (QGraphicsItem* item : scene->items(scenePos)) {
        if ((item->type() != vertexType && item->type() != edgeType) || !item->isVisible()
            || !view->isAncestorOf(item) || (exclude && exclude->isAncestorOf(item))) {
            continue;
        }
        found.append(item);
    }
    if (found.isEmpty()) {
        return nullptr;
    }
    // the page's pick order, as the hover has it: a point before an edge,
    // the nearest of a kind; off, the topmost
    QGraphicsItem* picked = PagePick::pick(found, scenePos);
    return picked ? picked : found.first();
}

Base::Vector3d PageSnap::canonical(TechDraw::DrawViewPart* view, const Base::Vector3d& geom)
{
    return TechDraw::CosmeticVertex::makeCanonicalPoint(view, DU::invertY(geom));
}
