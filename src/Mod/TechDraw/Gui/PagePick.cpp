// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>
#include <limits>
#include <vector>

#include <QGraphicsItem>
#include <QGraphicsPathItem>
#include <QGraphicsRectItem>
#include <QGraphicsScene>
#include <QGraphicsView>
#include <QLineF>
#include <QVariant>

#include <Mod/TechDraw/App/TechDrawParams.h>

#include "PagePick.h"
#include "QGIPrimPath.h"
#include "QGIView.h"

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
    tViewLabel = base + 135,  // a view's name, below it (QGCustomLabel)
    tBorder = base + 136,  // a view's frame (QGCustomBorder)
    tCollection = base + 110,
    tProjGroup = base + 113,
    tAnnotation = base + 120,
    tClip = base + 123,
    tCustomText = base + 130,
    tBalloon = base + 140,
    tBalloonLabel = base + 141,
    tSectionLine = base + 172,
    tHighlight = base + 176,  // a detail's circle and its reference letter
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

// the item data that holds PagePick::setPickable()'s switch
constexpr int OutOfOrderKey = 0x837;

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

// a dimension's label or its text (694): the item, or what it is part of up
// to its view, a dimension's label. Not the dimension itself, which is under
// the pointer along its lines and arrows too.
bool ofDimensionLabel(const QGraphicsItem* item)
{
    for (const QGraphicsItem* it = item; it && !isView(it->type()); it = it->parentItem()) {
        if (it->type() == tDatumLabel) {
            return true;
        }
    }
    return false;
}

// Out of the order (register 837): the item, or what it is part of up to its
// view, switched off by PagePick::setPickable() -- a dimension the Dimension
// tool keeps out of its way while it runs, the preview whose label follows
// the pointer among them. Picked, the hover went up to the first item that
// takes it, the view, and was turned off on all above that, the edge under
// the label too: on a view's outline, where the view is under the pointer,
// rule 694 gave the preview's label over an edge, and its lines -- which run
// through the label and so through the pointer -- beat a near miss. The whole
// dimension, its label, text, lines and arrows.
bool switchedOff(const QGraphicsItem* item)
{
    for (const QGraphicsItem* it = item; it && !isView(it->type()); it = it->parentItem()) {
        if (it->data(OutOfOrderKey).toBool()) {
            return true;
        }
    }
    return false;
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

// The pointer on a view's frame line itself, as it is drawn (683): its pen
// and a pixel's worth either side, at the page's zoom -- not the frame's area,
// which lies under the whole view. A frame drawn is how the user drags a
// view; within an edge's pick band at a small scale, it was the edge's.
bool onFrameLine(const QGraphicsItem* item, const QPointF& scenePos)
{
    if (item->type() != tBorder || !item->isVisible()) {
        return false;
    }
    auto frame = static_cast<const QGraphicsRectItem*>(item);
    const QPointF p = item->mapFromScene(scenePos);
    const QRectF r = frame->rect();
    double pixel = 1.0;
    if (item->scene() && !item->scene()->views().isEmpty()) {
        const double zoom = item->scene()->views().first()->transform().m11()
            * item->sceneTransform().m11();
        if (zoom > 0.0) {
            pixel = 1.0 / zoom;
        }
    }
    const double reach = frame->pen().widthF() / 2.0 + pixel;
    if (p.x() < r.left() - reach || p.x() > r.right() + reach || p.y() < r.top() - reach
        || p.y() > r.bottom() + reach) {
        return false;
    }
    const double nearest = std::min({std::abs(p.x() - r.left()), std::abs(p.x() - r.right()),
                                     std::abs(p.y() - r.top()), std::abs(p.y() - r.bottom())});
    return nearest <= reach;
}

// A detail's reference letter (1279): the text of its highlight, whose other
// part, the circle, is an edge of its own. The letter has no place in the
// order -- Steer lets it keep what comes to it where it is drawn on top -- but
// the pointer on it is on something: counted as on nothing, a dimension's line
// passing the letter took it from 5 px away.
bool isDetailLetter(const QGraphicsItem* item)
{
    return item->type() == tCustomText && item->parentItem()
        && item->parentItem()->type() == tHighlight;
}

// A view's label, its name below it (1410): what is by itself outside the
// order, and stands for its view, which it drags. Of what is in the order, an
// annotation, a balloon, it is a part like any other.
bool isViewLabel(const QGraphicsItem* item)
{
    return item->type() == tViewLabel && dynamic_cast<const QGIView*>(item->parentItem())
        && ownKind(item->parentItem()->type()) == Kind::None;
}

// The pointer is on the item itself, not only within its pick band: a line's
// or a point's ink (QGIPrimPath::onInk), anything without a band where Qt
// found it -- a label's box. An item that only gathers its parts' shapes (a
// dimension, a balloon, a leader, a section line) is on itself where one of
// its parts under the pointer is.
bool onItself(const QGraphicsItem* item, const QList<QGraphicsItem*>& under,
              const QPointF& scenePos)
{
    if (auto prim = dynamic_cast<const QGIPrimPath*>(item)) {
        return prim->getPickRadius() <= 0.0 || prim->onInk(prim->mapFromScene(scenePos));
    }
    bool parts = false;
    for (const QGraphicsItem* other : under) {
        if (other != item && item->isAncestorOf(other)) {
            if (!dynamic_cast<const QGIPrimPath*>(other)
                || onItself(other, under, scenePos)) {
                return true;
            }
            parts = true;
        }
    }
    return !parts;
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

void PagePick::setPickable(QGraphicsItem* item, bool pickable)
{
    if (item) {
        item->setData(OutOfOrderKey, pickable ? QVariant() : QVariant(true));
    }
}

QGraphicsItem* PagePick::pick(const QList<QGraphicsItem*>& under, const QPointF& scenePos)
{
    if (!enabled()) {
        return nullptr;
    }
    // A pick band does not take the pointer from what it is directly on
    // (631): the band is in screen pixels (602), and zoomed out it covers a
    // label sitting on an edge, or an arrow head next to a vertex. Where the
    // pointer is on something itself -- not a face, which only lies under
    // everything -- only such items are picked from, in the order; the bands
    // decide among near misses only when it is on nothing.
    // The order here has two more, both labels: a detail's reference letter
    // (1279), and a view's label (1410), a handle for its view: counted as
    // nothing, the view's own bottom edge took half of it on a large page shown
    // whole. The box of the label reaches a little out of the view, where the
    // view cannot be had: there it stays outside the order.
    auto kindIn = [&under](const QGraphicsItem* item) {
        return isDetailLetter(item)
                || (isViewLabel(item) && under.contains(item->parentItem()))
            ? Kind::Label
            : kindOf(item);
    };
    std::vector<bool> direct;
    direct.reserve(under.size());
    bool anyDirect = false;
    // whether the pointer is directly on edges only: no leader or label too
    bool directEdge = false;
    bool directOther = false;
    // whether it is directly on a dimension's text or label (694)
    bool directDimensionLabel = false;
    for (QGraphicsItem* item : under) {
        const Kind kind = item->isVisible() && !switchedOff(item) ? kindIn(item) : Kind::None;
        const bool on = kind != Kind::None && kind != Kind::Face
            && onItself(item, under, scenePos);
        direct.push_back(on);
        anyDirect = anyDirect || on;
        if (on) {
            directEdge = directEdge || kind == Kind::Edge;
            directOther = directOther || (kind != Kind::Edge && kind != Kind::Point);
            directDimensionLabel =
                directDimensionLabel || (kind == Kind::Label && ofDimensionLabel(item));
        }
    }
    // A point's band over the edge the pointer is on: the point, at any zoom
    // (register 677, points before edges) -- an edge ends at its vertexes, so
    // their bands always overlap it there. Not over a leader or a label the
    // pointer is on: 631's arrow head with a vertex's band over it stays the
    // dimension's, and so is a dimension's line crossing an edge there.
    const bool pointsOverEdge = directEdge && !directOther;
    // On nothing of the order itself but on a view's frame line: the frame,
    // which drags its view -- the bands of what is near decide only where
    // the pointer is on neither (683, 631's rule for the frame). Only a frame
    // nothing else lies over at the pointer: \a under is topmost first, and
    // an item drawn over the line that is none of the order -- a complex
    // section's change mark, a view's label -- keeps it, as Qt gives it.
    if (!anyDirect) {
        for (QGraphicsItem* item : under) {
            if (!item->isVisible()) {
                continue;
            }
            if (onFrameLine(item, scenePos)) {
                return item;
            }
            const int type = item->type();
            const bool bandOnly = dynamic_cast<const QGIPrimPath*>(item)
                && !onItself(item, under, scenePos);
            if (bandOnly || isView(type) || type == tBorder || kindOf(item) == Kind::Face) {
                continue;
            }
            break;
        }
    }
    QGraphicsItem* best = nullptr;
    Kind bestKind = Kind::None;
    double bestDistance = 0.0;
    for (int i = 0; i < under.size(); ++i) {
        QGraphicsItem* item = under[i];
        if (!item->isVisible() || switchedOff(item)) {
            continue;
        }
        const Kind kind = kindIn(item);
        if (kind == Kind::None || (best && kind > bestKind)) {
            continue;
        }
        if (anyDirect && kind != Kind::Face && !direct[i]
            && !(pointsOverEdge && kind == Kind::Point)) {
            continue;
        }
        // A dimension's text lying on an edge, the pointer on both: the
        // text (694; the user: "Text wins, only there"). The edge is had
        // anywhere along its length, the text only in its box (631's
        // point). Elsewhere the order stands (442): a point the pointer is
        // on still comes first, and a dimension's line crossing an edge is
        // a leader, not its label: the edge there (677).
        if (directDimensionLabel && kind == Kind::Edge) {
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
    // the view is what its label lights up and what a press on it takes
    return best && isViewLabel(best) ? best->parentItem() : best;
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
        // on top: nothing is steered past it. A view's label and its frame,
        // whose area is all of the view, take a press only to pass it on, and
        // no hover: stopped at, the two went to two things (1410)
        if (kindOf(item) == Kind::None && !isView(item->type()) && !isViewLabel(item)
            && item->type() != tBorder) {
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
