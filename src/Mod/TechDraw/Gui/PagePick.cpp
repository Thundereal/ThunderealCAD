// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cmath>
#include <limits>

#include <QGraphicsItem>
#include <QGraphicsPathItem>
#include <QGraphicsScene>
#include <QLineF>

#include <Mod/TechDraw/App/TechDrawParams.h>

#include "PagePick.h"

using namespace TechDrawGui;

namespace
{

// the item types, by QGraphicsItem::UserType + n (each class's Type)
constexpr int base = QGraphicsItem::UserType;
enum : int
{
    tView = base + 101,
    tViewPart = base + 102,
    tEdge = base + 103,
    tFace = base + 104,
    tVertex = base + 105,  // and QGICMark, a centre mark
    tDimension = base + 106,
    tDatumLabel = base + 107,
    tArrow = base + 109,
    tCollection = base + 110,
    tProjGroup = base + 113,
    tAnnotation = base + 120,
    tClip = base + 123,
    tBalloon = base + 140,
    tBalloonLabel = base + 141,
    tSectionLine = base + 172,
    tCenterLine = base + 174,
    tAreaLeaderHandle = base + 181,  // an area dimension's leader end (542)
    tDimLines = base + 175,
    tBreakLine = base + 178,
    tLeader = base + 232,
    tRichAnno = base + 233,
    tMText = base + 300,
    tTile = base + 325,
    tWeldSymbol = base + 340,
};

using PagePick::Kind;

// the kind an item has of itself; None for a part (text, a plain path) or
// something outside the order
Kind ownKind(int type)
{
    switch (type) {
        case tVertex:
        // the leader end a selected area dimension shows, to drag: a point,
        // or the face's edge under it takes the press (542)
        case tAreaLeaderHandle:
            return Kind::Point;
        case tEdge:
        case tSectionLine:
        case tCenterLine:
        case tBreakLine:
            return Kind::Edge;
        case tArrow:
        case tDimLines:
        case tLeader:
            return Kind::Leader;
        case tDatumLabel:
        case tDimension:
        case tBalloonLabel:
        case tBalloon:
        case tRichAnno:
        case tAnnotation:
        case tMText:
        case tTile:
        case tWeldSymbol:
            return Kind::Label;
        case tFace:
            return Kind::Face;
        default:
            return Kind::None;
    }
}

// a view: the walk up from a part stops here, its kind is not its parts'
bool isView(int type)
{
    return type == tView || type == tViewPart || type == tCollection || type == tProjGroup
        || type == tClip;
}

double segmentDistance(const QPointF& p, const QPointF& a, const QPointF& b)
{
    const QPointF ab = b - a;
    const double len2 = ab.x() * ab.x() + ab.y() * ab.y();
    double t = 0.0;
    if (len2 > 0.0) {
        t = ((p.x() - a.x()) * ab.x() + (p.y() - a.y()) * ab.y()) / len2;
        t = std::max(0.0, std::min(1.0, t));
    }
    return QLineF(p, a + ab * t).length();
}

// how far the pointer is from an item, to tell two of one kind apart: a
// point from its position, a line from its path, anything else 0 inside
// its shape
double distanceTo(const QGraphicsItem* item, Kind kind, const QPointF& scenePos)
{
    if (kind == Kind::Point) {
        return QLineF(item->scenePos(), scenePos).length();
    }
    const QPointF local = item->mapFromScene(scenePos);
    if (kind != Kind::Face) {
        if (auto path = dynamic_cast<const QGraphicsPathItem*>(item)) {
            double best = std::numeric_limits<double>::max();
            for (const QPolygonF& poly : path->path().toSubpathPolygons()) {
                for (int i = 1; i < poly.size(); ++i) {
                    best = std::min(best, segmentDistance(local, poly[i - 1], poly[i]));
                }
            }
            if (best < std::numeric_limits<double>::max()) {
                return best;
            }
        }
    }
    if (item->shape().contains(local)) {
        return 0.0;
    }
    const QRectF r = item->boundingRect();
    const double dx = std::max({r.left() - local.x(), 0.0, local.x() - r.right()});
    const double dy = std::max({r.top() - local.y(), 0.0, local.y() - r.bottom()});
    return std::hypot(dx, dy);
}

}  // namespace

bool PagePick::enabled()
{
    return TechDraw::TechDrawParams::getPickByKind();
}

Kind PagePick::kindOf(const QGraphicsItem* item)
{
    const QGraphicsItem* it = item;
    while (it) {
        const int type = it->type();
        const Kind kind = ownKind(type);
        if (kind != Kind::None) {
            // a section line's arrows are its own, an edge's
            if (kind == Kind::Leader && type == tArrow) {
                for (const QGraphicsItem* up = it->parentItem(); up && !isView(up->type());
                     up = up->parentItem()) {
                    if (ownKind(up->type()) == Kind::Edge) {
                        return Kind::Edge;
                    }
                }
            }
            return kind;
        }
        if (isView(type)) {
            return Kind::None;
        }
        it = it->parentItem();
    }
    return Kind::None;
}

QGraphicsItem* PagePick::pick(const QList<QGraphicsItem*>& under, const QPointF& scenePos)
{
    if (!enabled()) {
        return nullptr;
    }
    QGraphicsItem* best = nullptr;
    Kind bestKind = Kind::None;
    double bestDistance = 0.0;
    for (QGraphicsItem* item : under) {
        if (!item->isVisible()) {
            continue;
        }
        const Kind kind = kindOf(item);
        if (kind == Kind::None || (best && kind > bestKind)) {
            continue;
        }
        const double distance = distanceTo(item, kind, scenePos);
        // the topmost of equals: a later item replaces only when nearer
        if (!best || kind < bestKind || distance < bestDistance) {
            best = item;
            bestKind = kind;
            bestDistance = distance;
        }
    }
    return best;
}

QGraphicsItem* PagePick::hoverLeaf(const QList<QGraphicsItem*>& items)
{
    for (QGraphicsItem* item : items) {
        if (item->acceptHoverEvents()) {
            return item;
        }
    }
    return nullptr;
}

PagePick::Steer::Steer(QGraphicsScene* scene, const QList<QGraphicsItem*>& under,
                       QGraphicsItem* picked, What what, Qt::MouseButton button)
    : m_scene(scene)
    , m_what(what)
{
    if (!scene || !picked) {
        return;
    }
    auto takes = [what, button](const QGraphicsItem* item) {
        return what == What::Hover ? item->acceptHoverEvents()
                                   : bool(item->acceptedMouseButtons() & button);
    };
    QGraphicsItem* target = picked;
    while (target && !takes(target)) {
        target = target->parentItem();
    }
    // the event reaches the target only through the list it is in
    if (!target || !under.contains(target)) {
        return;
    }
    std::vector<QGraphicsItem*> above;
    for (QGraphicsItem* item : under) {
        if (item == target) {
            break;
        }
        if (item->isAncestorOf(target) || !takes(item)) {
            continue;
        }
        // something outside the order that takes the event on its own -- a
        // detail's reference letter, an image -- keeps it where it is drawn
        // on top: nothing is steered past it
        if (kindOf(item) == Kind::None && !isView(item->type())) {
            return;
        }
        above.push_back(item);
    }
    m_target = target;
    for (QGraphicsItem* item : above) {
        m_items.push_back(item);
        if (what == What::Hover) {
            item->setAcceptHoverEvents(false);
        }
        else {
            m_buttons.push_back(item->acceptedMouseButtons());
            item->setAcceptedMouseButtons(Qt::NoButton);
        }
    }
}

PagePick::Steer::~Steer()
{
    if (m_items.empty()) {
        return;
    }
    // only to the items still there: what the dispatch led to -- a dialog,
    // an edit, a recompute -- may have deleted some
    const QList<QGraphicsItem*> all = m_scene->items(Qt::AscendingOrder);
    for (std::size_t i = 0; i < m_items.size(); ++i) {
        if (!all.contains(m_items[i])) {
            continue;
        }
        if (m_what == What::Hover) {
            m_items[i]->setAcceptHoverEvents(true);
        }
        else {
            m_items[i]->setAcceptedMouseButtons(m_buttons[i]);
        }
    }
}
