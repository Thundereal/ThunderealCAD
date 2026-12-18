/***************************************************************************
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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

#include <Mod/TechDraw/App/TechDrawParams.h>
#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <QApplication>
# include <QGraphicsScene>
# include <QGraphicsSceneContextMenuEvent>
# include <QGraphicsSceneMouseEvent>
# include <QMenu>
# include <QPainter>
# include <QPainterPath>
# include <QStyleOptionGraphicsItem>
# include <QTimer>
#endif

#include <App/Application.h>
#include <App/AutoTransaction.h>
#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Tools.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>
#include <Gui/InputHint.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection.h>
#include <Mod/TechDraw/App/DrawUtil.h>

#include "Rez.h"
#include "DragStepOwner.h"
#include "MDIViewPage.h"
#include "PageSnap.h"
#include "PreferencesGui.h"
#include "QGIArrow.h"
#include "QGIEdge.h"
#include "QGISectionLine.h"
#include "QGIView.h"
#include "QGIViewPart.h"
#include "ViewProviderViewSection.h"
#include "ZVALUE.h"


#define ANSISTANDARD 0
#define ISOSTANDARD 1
#define SINGLEDIRECTIONMODE 0       //both arrows point along the section normal
#define MULTIDIRECTIONMODE 1        //the arrows point along the normal of their section line segment

using namespace TechDrawGui;
using namespace TechDraw;

QGISectionLine::QGISectionLine() :
    m_pathMode(false),
    m_arrowMode()
{
    m_symbol = "";
    m_symSize = 0.0;

    m_extLen = 1.5 * Rez::guiX(QGIArrow::getPrefArrowSize());   //is there a standard for this??
    m_arrowSize = QGIArrow::getPrefArrowSize();

    m_line = new QGIEdge(-1);
    addToGroup(m_line);
    // each arrow's stem an item of its own: the stem and its head are the
    // arrow a click flips, lit alone (register 658)
    m_extend1 = new QGIEdge(-2);
    addToGroup(m_extend1);
    m_extend2 = new QGIEdge(-2);
    addToGroup(m_extend2);
    m_arrow1 = new QGIArrow();
    addToGroup(m_arrow1);
    m_arrow2 = new QGIArrow();
    addToGroup(m_arrow2);
    m_symbol1 = new QGCustomText();
    m_symbol1->setTightBounding(true);
    m_symbol1->setZValue(ZVALUE::SECTIONLINE + 2);
    addToGroup(m_symbol1);
    m_symbol2 = new QGCustomText();
    m_symbol2->setTightBounding(true);
    m_symbol2->setZValue(ZVALUE::SECTIONLINE + 2);
    addToGroup(m_symbol2);

    setWidth(Rez::guiX(0.75));          //a default?
    setColor(getSectionColor());
}

QGISectionLine::~QGISectionLine()
{
    // a click on an arrow flips the section and the line is drawn anew:
    // the hint its hover showed goes with it, no hover leave coming
    if (m_flipHintShown) {
        if (auto mw = Gui::getMainWindow())
            mw->hideHints();
    }
}

void QGISectionLine::setInteractive(bool enable, bool movable)
{
    if (enable == m_interactive && movable == m_movablePoints)
        return;

    if (!enable)
        movable = false;
    m_movablePoints = movable;
    m_interactive = enable;
    setHandlesChildEvents(false);
    setAcceptHoverEvents(false);
    setFlag(QGraphicsItem::ItemIsSelectable, enable);
    setFlag(QGraphicsPathItem::ItemIsMovable, movable);
    m_line->setFlag(QGraphicsItem::ItemIsSelectable, enable);
    m_line->setFlag(QGraphicsItem::ItemIsMovable, movable);
    m_line->setAcceptHoverEvents(enable);
    for (auto stem : {m_extend1, m_extend2}) {
        stem->setFlag(QGraphicsItem::ItemIsSelectable, false);
        stem->setFlag(QGraphicsItem::ItemIsMovable, false);
    }
    m_symbol1->setFlag(QGraphicsItem::ItemIsSelectable, enable);
    m_symbol1->setFlag(QGraphicsItem::ItemIsMovable, enable);
    m_symbol1->setAcceptHoverEvents(enable);
    m_symbol2->setFlag(QGraphicsItem::ItemIsSelectable, enable);
    m_symbol2->setFlag(QGraphicsItem::ItemIsMovable, enable);
    m_symbol2->setAcceptHoverEvents(enable);
    // an arrow, its head or its stem, is clicked to flip the section
    // (register 658)
    for (QGraphicsItem* part : arrowParts()) {
        part->setAcceptHoverEvents(enable);
        part->setToolTip(enable ? QObject::tr("Click to flip the section direction")
                                : QString());
        if (enable)
            part->setCursor(Qt::PointingHandCursor);
        else
            part->unsetCursor();
    }

    for (auto cPointItem : m_changePointMarks) {
        cPointItem->setAcceptHoverEvents(enable);
        cPointItem->setFlag(QGraphicsItem::ItemIsSelectable, enable);
        if (movable)
            addMovableItem(cPointItem);
        else
            removeMovableItem(cPointItem);
    }
    
    setupEventFilter();
}

void QGISectionLine::setupEventFilter()
{
    if (m_movablePoints)
        m_moveProxy = m_line;
    addMovableItem(m_symbol1);
    addMovableItem(m_symbol2);
    // every part lights the whole line and names the section (register 608)
    addHoverPart(m_line);
    addHoverPart(m_arrow1);
    addHoverPart(m_arrow2);
    for (auto mark : m_changePointMarks) {
        addHoverPart(mark);
    }
    inherited::setupEventFilter();
    // the arrows' clicks, and the line's context menu (register 658); a
    // complex section's line is no move proxy, and has its menu too
    auto filtered = arrowParts();
    filtered.push_back(m_line);
    for (QGraphicsItem* item : filtered) {
        // once: the line, a move proxy, has the base's filter already,
        // and a filter installed twice is called twice
        item->removeSceneEventFilter(this);
        if (m_interactive)
            item->installSceneEventFilter(this);
    }
}

/** The section seen from the other side (register 658, the user: "how
 * about clicking the arrow to flip"): one step, "Flip section direction",
 * made once the event is done -- the recompute draws the base view and
 * this line anew.
 */
void QGISectionLine::flipSection()
{
    auto objT = getFeatureT();
    QTimer::singleShot(0, [objT]() {
        auto section = Base::freecad_dynamic_cast<TechDraw::DrawViewSection>(objT.getObject());
        if (!section)
            return;
        try {
            App::AutoTransaction guard(QT_TRANSLATE_NOOP("Command", "Flip section direction"));
            Gui::cmdAppObjectArgs(section, "flipDirection()");
            Gui::Command::updateActive();
        }
        catch (Base::Exception &e) {
            e.ReportException();
        }
    });
}

/** What the line's own menu offers (register 658: "any extra operation can
 * be available through context menu if no better place to put it"): the
 * flip, and the section's panel.
 */
void QGISectionLine::showContextMenu(QGraphicsSceneContextMenuEvent *ev)
{
    // by the actions' own signals, not exec()'s answer: one triggered
    // otherwise -- by its shortcut, by an accessibility tool -- counts too.
    // Each defers its work: the menu runs inside this line's event, and the
    // line goes with the recompute.
    QMenu menu;
    QAction* flip = menu.addAction(QObject::tr("Flip section direction"));
    flip->setToolTip(QObject::tr("See the section from the other side: its arrows turn round"));
    QObject::connect(flip, &QAction::triggered, [this]() { flipSection(); });
    QAction* edit = menu.addAction(QObject::tr("Edit section view..."));
    auto objT = getFeatureT();
    QObject::connect(edit, &QAction::triggered, [objT]() {
        QTimer::singleShot(0, [objT]() {
            if (auto vp = Base::freecad_dynamic_cast<ViewProviderViewSection>(
                    Gui::Application::Instance->getViewProvider(objT.getObject())))
                vp->doubleClicked();
        });
    });
    menu.exec(ev->screenPos());
}

std::vector<QGraphicsItem*> QGISectionLine::arrowParts() const
{
    return {m_arrow1, m_extend1, m_arrow2, m_extend2};
}

/// 1 or 2 for a part of the first or the second arrow, its head or its
/// stem; 0 for anything else
int QGISectionLine::arrowOf(const QGraphicsItem *item) const
{
    if (item == m_arrow1 || item == m_extend1)
        return 1;
    if (item == m_arrow2 || item == m_extend2)
        return 2;
    return 0;
}

bool QGISectionLine::arrowEvent(QGraphicsItem *watched, QEvent *event)
{
    const int arrow = arrowOf(watched);
    switch (event->type()) {
    case QEvent::GraphicsSceneHoverEnter: {
        // it reads as something to click: lit alone, not the line (the
        // user: "separate the preselection highlight for the arrow and the
        // line"), the hand, and the hint in the status bar
        m_arrowHovered = arrow;
        prettyArrow(arrow);
        // what is under the pointer is named: the section the arrow is of,
        // drawn there over its view (register 685) -- not the view, and not
        // the line lit with it (the page's own preselection lights nothing)
        QGIView::preselectItem(this, static_cast<QGraphicsSceneHoverEvent*>(event)->scenePos());
        using UI = Gui::InputHint::UserInput;
        Gui::getMainWindow()->showHints(
            {{QObject::tr("%1 flip the section direction"), {UI::MouseLeft}}});
        m_flipHintShown = true;
        return true;
    }
    case QEvent::GraphicsSceneHoverLeave:
        // from the head to its stem is a leave and an enter
        if (m_arrowHovered == arrow)
            m_arrowHovered = 0;
        prettyArrow(arrow);
        QGIView::unpreselectItem(this);
        if (m_flipHintShown) {
            m_flipHintShown = false;
            Gui::getMainWindow()->hideHints();
        }
        return true;
    case QEvent::GraphicsSceneMousePress: {
        auto ev = static_cast<QGraphicsSceneMouseEvent*>(event);
        if (ev->button() != Qt::LeftButton)
            return false;
        // taken: the arrow has the mouse until the release
        m_pressTimer.start();
        m_dragStarted = false;
        m_arrowPressed = arrow;
        return true;
    }
    case QEvent::GraphicsSceneMouseMove:
        if (m_arrowPressed == arrow) {
            isDrag(static_cast<QGraphicsSceneMouseEvent*>(event));
            return true;
        }
        return false;
    case QEvent::GraphicsSceneMouseRelease: {
        if (m_arrowPressed != arrow)
            return false;
        m_arrowPressed = 0;
        auto ev = static_cast<QGraphicsSceneMouseEvent*>(event);
        // a click, not a drag: the mouse not gone as far from the press as
        // starts a drag, nor held as long (isDrag)
        if (ev->button() == Qt::LeftButton && !isDrag(ev))
            flipSection();
        return true;
    }
    case QEvent::GraphicsSceneMouseDoubleClick:
        // The second press of a double-click: the first click flipped the
        // section, this one does nothing -- no second flip, no edit (the
        // page's double-click passes an arrow by, QGIView::editTargetOf).
        // Editing is the line's double-click and its menu (608, 658).
        return static_cast<QGraphicsSceneMouseEvent*>(event)->button() == Qt::LeftButton;
    default:
        return false;
    }
}

bool QGISectionLine::sceneEventFilter(QGraphicsItem *watched, QEvent *event)
{
    if (event->type() == QEvent::GraphicsSceneContextMenu && m_interactive
        && (watched == m_line || arrowOf(watched)
            || watched == m_symbol1 || watched == m_symbol2 || isChangePointMark(watched))) {
        showContextMenu(static_cast<QGraphicsSceneContextMenuEvent*>(event));
        return true;
    }
    if (arrowOf(watched)) {
        return arrowEvent(watched, event);
    }
    if (event->type() == QEvent::GraphicsSceneMousePress) {
        // a new press on the line or a mark: a click until it is a drag
        m_pressTimer.start();
        m_dragStarted = false;
    }
    const bool release = event->type() == QEvent::GraphicsSceneMouseRelease;
    if (watched == m_line && event->type() == QEvent::GraphicsSceneMouseMove && !pathMode()) {
        auto ev = static_cast<QGraphicsSceneMouseEvent*>(event);
        if (ev->buttons() & Qt::LeftButton) {
            if (!m_snapDrag) {
                snapDragStart();
            }
            // Qt moves the line freely first (the movable item), then it is
            // put across onto what is under the pointer
            const bool res = inherited::sceneEventFilter(watched, event);
            snapDragMove(ev);
            return res;
        }
    }
    const bool res = inherited::sceneEventFilter(watched, event);
    if (watched == m_line && release && m_snapDrag) {
        snapDragEnd();
    }
    return res;
}

QPointF QGISectionLine::sectionNormal() const
{
    QPointF dir = mapToParent(m_end) - mapToParent(m_start);
    const double len = std::hypot(dir.x(), dir.y());
    if (len <= 0.0) {
        return {};
    }
    dir /= len;
    return {-dir.y(), dir.x()};
}

void QGISectionLine::readOutline()
{
    m_outlineKnown = false;
    auto base = dynamic_cast<QGIViewPart*>(parentItem());
    const QPointF normal = sectionNormal();
    if (!base || normal.isNull()) {
        return;
    }
    // the drawn edges, curves flattened, in the base view's own frame: the
    // extremes along the normal are the part's in 3D too, the normal lying
    // in the view's plane
    bool any = false;
    for (QGraphicsItem* child : base->childItems()) {
        if (child->type() != QGIEdge::Type) {
            continue;
        }
        auto edge = static_cast<QGIEdge*>(child);
        for (const QPolygonF& poly : edge->path().toSubpathPolygons()) {
            for (const QPointF& p : poly) {
                const QPointF at = base->mapFromItem(edge, p);
                const double across = at.x() * normal.x() + at.y() * normal.y();
                if (!any) {
                    m_outlineLow = m_outlineHigh = across;
                    any = true;
                }
                m_outlineLow = std::min(m_outlineLow, across);
                m_outlineHigh = std::max(m_outlineHigh, across);
            }
        }
    }
    m_outlineKnown = any && m_outlineHigh > m_outlineLow;
}

bool QGISectionLine::onOutline(const QPointF &parentPoint) const
{
    if (!m_outlineKnown) {
        return false;
    }
    const QPointF normal = sectionNormal();
    const double across = parentPoint.x() * normal.x() + parentPoint.y() * normal.y();
    // a hair inside counts: a curve's flattened extreme falls short of its
    // true one, and a vertex there lies beyond it
    constexpr double tolerance = 0.05;
    return across <= m_outlineLow + tolerance || across >= m_outlineHigh - tolerance;
}

void QGISectionLine::snapDragStart()
{
    m_snapDrag = true;
    // called before Qt moves the line for this first move: where it began
    m_snapFrom = pos();
    readOutline();
    m_snapDoc.clear();
    m_snapObj.clear();
    m_snapSub.clear();
    // the base view keeps its dots meanwhile: the drag began in it, and the
    // page keeps a drag's view aimed at (QGVPage::aimAt, register 469)
    using UI = Gui::InputHint::UserInput;
    Gui::getMainWindow()->showHints({
        {QObject::tr("%1 move the section line, snapped to the highlighted point or edge"),
         {UI::MouseMoveLeft}},
        {QObject::tr("%1 move it freely"), {{PageSnap::freeKey(), UI::MouseMoveLeft}}},
        {QObject::tr("%1 cancel"), {UI::KeyEscape}},
    });
}

void QGISectionLine::snapPreselect(QGraphicsItem *item, const QPointF &scenePos)
{
    std::string doc, obj, sub;
    if (!item || !QGIView::selectionNameOf(item, doc, obj, sub) || sub.empty()) {
        doc.clear();
        obj.clear();
        sub.clear();
    }
    if (doc == m_snapDoc && obj == m_snapObj && sub == m_snapSub) {
        return;
    }
    if (!m_snapSub.empty()) {
        const Gui::SelectionChanges& pre = Gui::Selection().getPreselection();
        if (pre.pDocName && pre.pObjectName && pre.pSubName && m_snapDoc == pre.pDocName
            && m_snapObj == pre.pObjectName && m_snapSub == pre.pSubName) {
            Gui::Selection().rmvPreselect();
        }
    }
    m_snapDoc = doc;
    m_snapObj = obj;
    m_snapSub = sub;
    if (!sub.empty()) {
        QGIView::preselectItem(item, scenePos);
    }
}

void QGISectionLine::snapDragMove(QGraphicsSceneMouseEvent *ev)
{
    auto base = dynamic_cast<QGIViewPart*>(parentItem());
    if (!base || !scene()) {
        return;
    }
    const QPointF a = mapToParent(m_start);
    QPointF dir = mapToParent(m_end) - a;
    const double len = std::hypot(dir.x(), dir.y());
    if (len <= 0.0) {
        return;
    }
    dir /= len;
    const QPointF normal(-dir.y(), dir.x());
    // Across only, free or snapped: the line's ends are the section's
    // origin +- half the view's size, so a move along the line would slide
    // it off the middle of the view, and changes nothing of the cut
    const QPointF moved = pos() - m_snapFrom;
    setPos(m_snapFrom + normal * (moved.x() * normal.x() + moved.y() * normal.y()));
    if (PageSnap::isFree(ev->modifiers())) {
        snapPreselect(nullptr, ev->scenePos());
        return;
    }
    // the drag holds the mouse: no hover reaches what is under it, so the
    // line asks the page itself
    snapPreselect(PageSnap::elementAt(scene(), ev->scenePos(), base, this), ev->scenePos());
    if (m_snapSub.empty()) {
        return;
    }
    // what it resolves to is read from that preselection
    const PageSnap::Target target = PageSnap::resolve(scene(), ev->scenePos(), false, base);
    if (target.kind != PageSnap::Kind::Vertex && target.kind != PageSnap::Kind::Edge) {
        return;
    }
    const QPointF p = mapToParent(mapFromScene(target.scenePos));
    if (onOutline(p)) {
        // a plane there only touches the part, and the section would cut
        // nothing (register 489): no snap, nothing highlighted, the line
        // where the pointer put it
        snapPreselect(nullptr, ev->scenePos());
        return;
    }
    // across, along the section's normal, so the section's plane passes
    // through the point
    const QPointF delta = p - mapToParent(m_start);
    const double across = delta.x() * normal.x() + delta.y() * normal.y();
    setPos(pos() + normal * across);
}

void QGISectionLine::snapDragEnd()
{
    if (!m_snapDrag) {
        return;
    }
    m_snapDrag = false;
    snapPreselect(nullptr, QPointF());
    Gui::getMainWindow()->hideHints();
}

void QGISectionLine::draw()
{
    prepareGeometryChange();
    int format = getPrefSectionStandard();
    if (format == ANSISTANDARD) {                           //"ASME"/"ANSI"
        extensionEndsTrad();
    } else {
        extensionEndsISO();
    }

    if (!pathMode()) {
        makeSectionLine();
    }
    makeExtensionLine();
    makeArrows();
    makeSymbols();
    makeChangePointMarks();
    setTools();
    inherited::draw();
}

void QGISectionLine::makeExtensionLine()
{
    for (auto stem : {m_extend1, m_extend2}) {
        stem->setCapStyle(Qt::FlatCap);
        stem->setStyle(Qt::SolidLine);
        stem->setNormalColor(getSectionColor());
        stem->setWidth(getWidth());
    }

    QPainterPath pp1;
    pp1.moveTo(m_beginExt1);
    pp1.lineTo(m_endExt1);
    m_extend1->setPath(pp1);

    QPainterPath pp2;
    pp2.moveTo(m_beginExt2);
    pp2.lineTo(m_endExt2);
    m_extend2->setPath(pp2);
}

//make the traditional straight section line
void QGISectionLine::makeSectionLine()
{
    QPainterPath pp;
    pp.moveTo(m_start);
    pp.lineTo(m_end);
    m_line->setPath(pp);
}

void QGISectionLine::makeArrows()
{
    int format = getPrefSectionStandard();
    if (format == ANSISTANDARD) {
        makeArrowsTrad();
    } else {
        makeArrowsISO();
    }
}

//make Euro (ISO) Arrows
void QGISectionLine::makeArrowsISO()
{
    m_arrow1->setStyle(0);
    m_arrow1->setSize(QGIArrow::getPrefArrowSize());
    m_arrow1->setPos(m_start);
    m_arrow2->setStyle(0);
    m_arrow2->setSize(QGIArrow::getPrefArrowSize());
    m_arrow2->setPos(m_end);

    if (m_arrowMode == SINGLEDIRECTIONMODE) {
        double arrowRotation = getArrowRotation(m_arrowDir);
        m_arrow1->setRotation(arrowRotation);                   //rotation = 0  ==>  ->  horizontal, pointing right
        m_arrow2->setRotation(arrowRotation);
    } else {
        double arrowRotation1 = getArrowRotation(m_arrowDir1);
        m_arrow1->setRotation(arrowRotation1);
        double arrowRotation2 = getArrowRotation(m_arrowDir2);
        m_arrow2->setRotation(arrowRotation2);
    }
    m_arrow1->draw();
    m_arrow2->draw();
}

//make traditional (ASME) section arrows
void QGISectionLine::makeArrowsTrad()
{
    m_arrow1->setStyle(0);
    m_arrow1->setSize(QGIArrow::getPrefArrowSize());
    m_arrow2->setStyle(0);
    m_arrow2->setSize(QGIArrow::getPrefArrowSize());

    if (m_arrowMode == SINGLEDIRECTIONMODE) {
        double arrowRotation = getArrowRotation(m_arrowDir);
        m_arrow1->setRotation(arrowRotation);                   //rotation = 0  ==>  ->  horizontal, pointing right
        m_arrow2->setRotation(arrowRotation);
        m_arrowPos1 = getArrowPosition(m_arrowDir, m_start);
        m_arrow1->setPos(m_arrowPos1);
        m_arrowPos2 = getArrowPosition(m_arrowDir, m_end);
        m_arrow2->setPos(m_arrowPos2);
    } else {
        double arrowRotation1 = getArrowRotation(m_arrowDir1);
        m_arrow1->setRotation(arrowRotation1);
        m_arrowPos1 = getArrowPosition(m_arrowDir1, m_start);
        m_arrow1->setPos(m_arrowPos1);
        double arrowRotation2 = getArrowRotation(m_arrowDir2);
        m_arrow2->setRotation(arrowRotation2);
        m_arrowPos2 = getArrowPosition(m_arrowDir2, m_end);
        m_arrow2->setPos(m_arrowPos2);
    }

    m_arrow1->draw();
    m_arrow2->draw();
}

void QGISectionLine::calcSymbolPos(QPointF &symPos1, QPointF &symPos2)
{
    QRectF symRect = m_symbol1->relaxedBoundingRect();
    double symHeight = symRect.height();
    double gap = 0.5 * symHeight;  //symHeight as surrogate for char box

    int format = getPrefSectionStandard();
    if (format == ANSISTANDARD) {
        //arrows go at arrowhead position.
        QPointF motion1(m_arrowDir1.x, -m_arrowDir1.y);    //move in same direction as arrow
        QPointF motion2(m_arrowDir2.x, -m_arrowDir2.y);     //Qt y coords!
        symPos1 = m_arrowPos1 + motion1 * gap;
        symPos2 = m_arrowPos2 + motion2 * gap;
    } else {
        //symbols go at ends of extensions
        QPointF motion1(-m_arrowDir1.x, m_arrowDir1.y);     //move away from extension end
        QPointF motion2(-m_arrowDir2.x, m_arrowDir2.y);     //Qt y coords!
        symPos1 = m_endExt1 + motion1 * gap;
        symPos2 = m_endExt2 + motion2 * gap;
    }

}

void QGISectionLine::updateSymbolOffset(bool store)
{
    QPointF symPos1, symPos2;
    calcSymbolPos(symPos1, symPos2);

    auto rect1 = m_symbol1->boundingRect();
    auto rect2 = m_symbol2->boundingRect();

    auto pos1 = m_symbol1->pos() - rect1.center();
    pos1 = QTransform().rotate(rotation() - 360).map(pos1);
    pos1 += rect1.center() + QPointF(rect1.width()/2, rect1.height()/2);
    m_symbolOffset1 = pos1 - symPos1;

    auto pos2 = m_symbol2->pos() - rect2.center();
    pos2 = QTransform().rotate(rotation() - 360).map(pos2);
    pos2 += rect2.center() + QPointF(rect2.width()/2, rect2.height()/2);
    m_symbolOffset2 = pos2 - symPos2;

    // Written once, at the release, and only when the symbol moved: a step
    // per move flooded the undo list, and a click left a step (register 330)
    auto vp = store ? getFeatureViewProvider<ViewProviderViewSection>() : nullptr;
    auto same = [](const Base::Vector3d& a, const QPointF& b) {
        return (a - DrawUtil::toVector3d(b)).Length() < 1e-7;
    };
    if (vp && !(same(vp->SymbolOffset1.getValue(), m_symbolOffset1)
                && same(vp->SymbolOffset2.getValue(), m_symbolOffset2))) {
        try {
            // the drag's step is the section's own, not that of another
            // object's edit running in the page (register 358)
            DragStepOwner owner(vp->getObject());
            // named for the move in any edit: the AutoTransaction alone
            // joined the step an edit running in the page had booked, and
            // took its name (register 362)
            Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Move section symbol"));
            {
                App::AutoTransaction guard(QT_TRANSLATE_NOOP("Command", "Move section symbol"),
                        /* tmpName */false, /* recordViewObject */true);
                Base::ObjectStatusLocker<App::Property::Status,App::Property> guard1(App::Property::User1, &vp->SymbolOffset1);
                Base::ObjectStatusLocker<App::Property::Status,App::Property> guard2(App::Property::User1, &vp->SymbolOffset2);
                vp->SymbolOffset1.setValue(DrawUtil::toVector3d(m_symbolOffset1));
                vp->SymbolOffset2.setValue(DrawUtil::toVector3d(m_symbolOffset2));
            }
            Gui::Command::commitCommand();
        } catch (const Base::Exception &e) {
            e.ReportException();
        }
    }

    makeSymbols();
    update();
}

void QGISectionLine::makeSymbols()
{
    prepareGeometryChange();

    int fontSize = QGIView::exactFontSize(Base::Tools::toStdString(m_symFont.family()), m_symSize);
    m_symFont.setPixelSize(fontSize);
    m_symbol1->setFont(m_symFont);
    m_symbol1->setPlainText(QString::fromUtf8(m_symbol));
    m_symbol2->setFont(m_symFont);
    m_symbol2->setPlainText(QString::fromUtf8(m_symbol));

    QPointF symPos1, symPos2;
    calcSymbolPos(symPos1, symPos2);

    symPos1 += m_symbolOffset1;
    symPos2 += m_symbolOffset2;

    m_symbol1->centerAt(symPos1);
    m_symbol2->centerAt(symPos2);

    m_symbol1->setTransformOriginPoint(m_symbol1->mapFromParent(symPos1));
    m_symbol1->setRotation(360.0 - rotation());         //to Qt angle
    m_symbol2->setTransformOriginPoint(m_symbol2->mapFromParent(symPos2));
    m_symbol2->setRotation(360.0 - rotation());
}

//extension lines are on the stock side of the section line
void QGISectionLine::extensionEndsTrad()
{
    if (m_arrowMode == SINGLEDIRECTIONMODE) {
        QPointF offsetDir(m_arrowDir.x, -m_arrowDir.y);   //inverted Y
        offsetDir = DrawUtil::normalize(offsetDir);

        //draw from section line endpoint
        QPointF offsetEnd = m_extLen * offsetDir;
        m_beginExt1 = m_start;
        m_endExt1   = m_start + offsetEnd;
        m_beginExt2 = m_end;
        m_endExt2   = m_end + offsetEnd;
   } else {
        //extension lines run from point on section line to arrowhead
        m_beginExt1 = m_start;
        m_endExt1   = getArrowPosition(m_arrowDir1, m_start);
        m_beginExt2 = m_end;
        m_endExt2   = getArrowPosition(m_arrowDir2, m_end);
    }
}

//the extension lines are on the waste side of the section line!
void QGISectionLine::extensionEndsISO()
{
    if (m_arrowMode == SINGLEDIRECTIONMODE) {
        QPointF offsetDir(-m_arrowDir.x, m_arrowDir.y);     //reversed and inverted y
        offsetDir = DrawUtil::normalize(offsetDir);

        //draw from section line endpoint less arrow length
        QPointF offsetStart = offsetDir * Rez::guiX(QGIArrow::getPrefArrowSize());
        QPointF offsetEnd = m_extLen * offsetDir;

        m_beginExt1 = m_start + offsetStart;
        m_endExt1   = m_start + offsetStart + offsetEnd;
        m_beginExt2 = m_end + offsetStart;
        m_endExt2   = m_end + offsetStart + offsetEnd;
    } else {
        //extension lines run in reverse of arrow direction from base of arrowhead for distance m_extLen
        QPointF offsetDir1(-m_arrowDir1.x, m_arrowDir1.y);      //reversed and inverted y
        offsetDir1 = DrawUtil::normalize(offsetDir1);
        QPointF offsetStart1 =  offsetDir1 * Rez::guiX(QGIArrow::getPrefArrowSize());
        QPointF offsetEnd1 = m_extLen * offsetDir1;
        m_beginExt1 = m_start + offsetStart1;
        m_endExt1   = m_start + offsetStart1 + offsetEnd1;

        QPointF offsetDir2(-m_arrowDir2.x, m_arrowDir2.y);      //reversed and inverted y
        offsetDir2 = DrawUtil::normalize(offsetDir2);
        QPointF offsetStart2 =  offsetDir2 * Rez::guiX(QGIArrow::getPrefArrowSize());
        QPointF offsetEnd2 = m_extLen * offsetDir2;
        m_beginExt2 = m_end + offsetStart2;
        m_endExt2   = m_end + offsetStart2 + offsetEnd2;
    }
}

void QGISectionLine::makeChangePointMarks()
{
    double segmentLength = 0.50 * QGIArrow::getPrefArrowSize();
    int i = 0;
    while (m_changePointMarks.size() > m_changePointData.size()) {
        auto cPoint = m_changePointMarks.back();
        m_changePointMarks.pop_back();
        removeMovableItem(cPoint);
        removeHoverPart(cPoint);
        cPoint->hide();
        scene()->removeItem(cPoint);
        delete cPoint;
    }
    for (auto& cPoint : m_changePointData) {
        QGIEdge *cPointItem;
        if (i >= static_cast<int>(m_changePointMarks.size())) {
            cPointItem = new QGIEdge(i);
            addToGroup(cPointItem);
            if (m_movablePoints)
                addMovableItem(cPointItem);
            m_changePointMarks.push_back(cPointItem);
            cPointItem->setZValue(ZVALUE::SECTIONLINE + 1);
            cPointItem->installSceneEventFilter(this);
            addHoverPart(cPointItem);
            cPointItem->setAcceptHoverEvents(m_interactive);
            cPointItem->setFlag(QGraphicsItem::ItemIsSelectable, m_interactive);
        } else
            cPointItem = m_changePointMarks[i];
        ++i;

        cPointItem->setWidth(2*getWidth());
        cPointItem->setNormalColor(getSectionColor());
        cPointItem->setStyle(Qt::SolidLine);

        QPainterPath pPath;
        QPointF start = cPoint.getPreDirection() * segmentLength;
        QPointF end   = cPoint.getPostDirection() * segmentLength;
        pPath.moveTo(Rez::guiPt(start));
        pPath.lineTo(QPointF(0,0));
        pPath.lineTo(Rez::guiPt(end));

        cPointItem->setPath(pPath);
        cPointItem->setPos(Rez::guiPt(cPoint.getLocation()));
    }
}

void QGISectionLine::setEnds(const Base::Vector3d &l1, const Base::Vector3d &l2)
{
    m_start = QPointF(l1.x, l1.y);
    m_end = QPointF(l2.x, l2.y);
}

void QGISectionLine::setEnds(const QPointF &start, const QPointF &end)
{
    m_start = start;
    m_end = end;
}

void QGISectionLine::setBounds(double x1, double y1, double x2, double y2)
{
    m_start = QPointF(x1, y1);
    m_end = QPointF(x2, y2);
}

void QGISectionLine::setSymbol(char* sym)
{
    m_symbol = sym;
}

void QGISectionLine::setDirection(double xDir, double yDir)
{
    Base::Vector3d newDir(xDir, yDir, 0.0);
    setDirection(newDir);
}

void QGISectionLine::setDirection(const Base::Vector3d &dir)
{
    m_arrowMode = SINGLEDIRECTIONMODE;
    m_arrowDir = dir;
    m_arrowDir.Normalize();
    m_arrowDir1 = dir;
    m_arrowDir1.Normalize();
    m_arrowDir2 = dir;
    m_arrowDir2.Normalize();
}

void QGISectionLine::setArrowDirections(const Base::Vector3d &dir1, const Base::Vector3d &dir2)
{
    m_arrowMode = MULTIDIRECTIONMODE;
    m_arrowDir1 = dir1;
    m_arrowDir1.Normalize();
    m_arrowDir2 = dir2;
    m_arrowDir2.Normalize();
}

//convert an arrow direction vector into a Qt rotation angle degrees
double QGISectionLine::getArrowRotation(const Base::Vector3d &arrowDir)
{
    double angle = atan2f(arrowDir.y, arrowDir.x);
    if (angle < 0.0) {
        angle = 2 * M_PI + angle;
    }
    double arrowRotation = 360.0 - angle * (180.0/M_PI);   //convert to Qt rotation (clockwise degrees)
    return arrowRotation;
}

QPointF QGISectionLine::getArrowPosition(const Base::Vector3d &arrowDir, const QPointF &refPoint)
{
    QPointF qArrowDir(arrowDir.x, -arrowDir.y);              //remember Y dir is flipped
    qArrowDir = DrawUtil::normalize(qArrowDir);

    double offsetLength = m_extLen + Rez::guiX(QGIArrow::getPrefArrowSize());
    QPointF offsetVec = offsetLength * qArrowDir;

    return QPointF(refPoint + offsetVec);
}

void QGISectionLine::setFont(QFont f, double fsize)
{
    m_symFont = f;
    m_symSize = fsize;
}

void QGISectionLine::setPath(const QPainterPath& path)
{
    m_line->setPath(path);
}

void QGISectionLine::setChangePoints(const TechDraw::ChangePointVector &changePointData)
{
    m_changePointData = changePointData;
    clearChangePointMarks();
}

void QGISectionLine::clearChangePoints()
{
    clearChangePointMarks();
    m_changePointData.clear();
}

void QGISectionLine::clearChangePointMarks()
{
    if (!m_changePointMarks.empty()) {
        for (auto& cPoint : m_changePointMarks) {
            removeMovableItem(cPoint);
            cPoint->hide();
            scene()->removeItem(cPoint);
            delete cPoint;
        }
        m_changePointMarks.clear();
    }
}

void QGISectionLine::setSectionColor(const QColor &c)
{
    setColor(c);
}

QColor QGISectionLine::getSectionColor()
{
    return PreferencesGui::sectionLineQColor();
}

//ASME("traditional") vs ISO("reference arrow method") arrows
int QGISectionLine::getPrefSectionStandard()
{
    return Preferences::getPreferenceGroup("Standards")->GetInt("SectionLineStandard", TechDraw::TechDrawParams::defaultSectionLineStandard());
}


void QGISectionLine::setTools()
{
    // The pen carries the dash pattern; hand it to the edge before the
    // style, so a caller that only used setStyle() still overrides.
    m_line->setLinePen(m_pen);
    m_line->setStyle(m_styleCurrent);
    m_line->setWidth(m_width);
    m_line->setNormalColor(m_colCurrent);
    m_line->setCapStyle(Qt::RoundCap);

    m_arrow1->setNormalColor(m_colCurrent);
    m_arrow1->setFillColor(m_colCurrent);
    m_arrow1->setPrettyNormal();
    m_arrow2->setNormalColor(m_colCurrent);
    m_arrow2->setFillColor(m_colCurrent);
    m_arrow2->setPrettyNormal();

    m_symbol1->setDefaultTextColor(m_colCurrent);
    m_symbol2->setDefaultTextColor(m_colCurrent);
}

/// An arrow, head and stem, as the line has it, but lit while the pointer
/// is on it alone (register 658)
void QGISectionLine::prettyArrow(int arrow)
{
    if (arrow != 1 && arrow != 2)
        return;
    QGIArrow* head = arrow == 1 ? m_arrow1 : m_arrow2;
    QGIEdge* stem = arrow == 1 ? m_extend1 : m_extend2;
    if (arrow == m_arrowHovered) {
        head->setPrettyPre();
        stem->setPrettyPre();
    }
    else if (isSelected()) {
        head->setPrettySel();
        stem->setPrettySel();
    }
    else {
        head->setPrettyNormal();
        stem->setPrettyNormal();
    }
}

void QGISectionLine::setPrettyPre()
{
    m_line->setPrettyPre();

    m_symbol1->setPrettyPre();
    m_symbol2->setPrettyPre();
    // the line lit, not its arrows: each is a target of its own (658)
    prettyArrow(1);
    prettyArrow(2);
    for (auto pointItem : m_changePointMarks) {
        pointItem->setPrettyPre();
    }
}

void QGISectionLine::setPrettySel()
{
    m_line->setPrettySel();

    prettyArrow(1);
    prettyArrow(2);
    if (m_symbol1->hasHover())
        m_symbol1->setPrettyPre();
    else
        m_symbol1->setPrettySel();
    if (m_symbol2->hasHover())
        m_symbol2->setPrettyPre();
    else
        m_symbol2->setPrettySel();
    for (auto pointItem : m_changePointMarks) {
        if (pointItem->hasHover())
            pointItem->setPrettyPre();
        else
            pointItem->setPrettySel();
    }
}

void QGISectionLine::setPrettyNormal()
{
    m_line->setPrettyNormal();

    prettyArrow(1);
    prettyArrow(2);
    if (m_symbol1->hasHover())
        m_symbol1->setPrettyPre();
    else if (m_symbol1->isSelected())
        m_symbol1->setPrettySel();
    else
        m_symbol1->setPrettyNormal();
    if (m_symbol2->hasHover())
        m_symbol2->setPrettyPre();
    else if (m_symbol2->isSelected())
        m_symbol2->setPrettySel();
    else
        m_symbol2->setPrettyNormal();
    for (auto pointItem : m_changePointMarks) {
        if (pointItem->hasHover())
            pointItem->setPrettyPre();
        else if (pointItem->isSelected())
            pointItem->setPrettySel();
        else
            pointItem->setPrettyNormal();
    }
}

QPainterPath QGISectionLine::shape() const
{
    return QPainterPath();
}

// Whether the press since the last one is a drag, not a click: the mouse
// went as far from where its button came down as starts a drag anywhere
// else, at any time in it, or the button was held as long as starts one.
// Only the distance at the release used to count, and a line could not be
// moved by less than that (docs/HandsOnQueue.md entry 231, the reporter
// 2026-10-28: "as if the section line can only be placed at some discrete
// number of possible positions"); the time keeps a quick click with a
// shaking hand a click.
bool QGISectionLine::isDrag(const QGraphicsSceneMouseEvent *ev)
{
    if (!m_dragStarted) {
        const QPoint gone = ev->screenPos() - ev->buttonDownScreenPos(Qt::LeftButton);
        m_dragStarted = gone.manhattanLength() >= QApplication::startDragDistance()
            || (m_pressTimer.isValid()
                && m_pressTimer.elapsed() >= QApplication::startDragTime());
    }
    return m_dragStarted;
}

bool QGISectionLine::isChangePointMark(const QGraphicsItem *item) const
{
    return std::find(m_changePointMarks.begin(), m_changePointMarks.end(), item)
        != m_changePointMarks.end();
}

// the two-point line follows its points
void QGISectionLine::followChangePoints()
{
    if (m_changePointData.size() != 2)
        return;
    setEnds(Rez::guiX(m_changePointData[0].getLocation()),
            Rez::guiX(m_changePointData[1].getLocation()));
    if (m_arrowMode == SINGLEDIRECTIONMODE) {
        QPointF dir = m_changePointData[0].getPostDirection();
        setDirection(dir.y(), dir.x());
    }
}

// Esc or another mouse button aborts a drag of the line, of a change
// point mark or of a symbol (docs/DragAbort.md): none writes before its
// release.
bool QGISectionLine::canAbortDrag(QGraphicsItem *item) const
{
    return item == m_line || isChangePointMark(item) || item == m_symbol1
        || item == m_symbol2;
}

// The line is back where it was at the press (QGIDecoration::abortDrag); a
// mark's drag also turned the points, which go back as they were.
void QGISectionLine::onDragAborted(QGraphicsItem *item)
{
    m_dragStarted = false;
    if (item == m_line) {
        snapDragEnd();
    }
    if (item == m_symbol1 || item == m_symbol2) {
        // the offsets as stored, which the drag did not touch
        if (auto vp = getFeatureViewProvider<ViewProviderViewSection>()) {
            m_symbolOffset1 = DrawUtil::toQPointF(vp->SymbolOffset1.getValue());
            m_symbolOffset2 = DrawUtil::toQPointF(vp->SymbolOffset2.getValue());
        }
        makeSymbols();
        update();
        return;
    }
    if (item != m_line && m_markDragging) {
        m_markDragging = false;
        m_changePointData = m_changePointsAtPress;
        followChangePoints();
        draw();
    }
}

void QGISectionLine::onItemMoved(QGraphicsItem *item, QPointF &oldPos, QGraphicsSceneMouseEvent *ev)
{
    auto doneMoving = [this](const char *msg,
                             const TechDraw::ChangePointVector &changePointData) {
        auto objT = getFeatureT();
        QTimer::singleShot(0, [changePointData, objT, msg]() {
            if (auto drawSection = Base::freecad_dynamic_cast<TechDraw::DrawViewSection>(objT.getObject())) {
                try {
                    // the drag's step is the section's own, named for the move,
                    // as a symbol's drag is: an AutoTransaction alone joined the
                    // step another panel open in the page had booked, took its
                    // name, and went with it (registers 358, 362, 675)
                    DragStepOwner owner(drawSection);
                    Gui::Command::openCommand(msg);
                    {
                        App::AutoTransaction guard(msg);
                        drawSection->setChangePoints(changePointData);
                    }
                    Gui::Command::updateActive();
                    Gui::Command::commitCommand();
                } catch (Base::Exception &e) {
                    e.ReportException();
                }
            }
        });
    };

    if (ev->type() == QEvent::GraphicsSceneMouseMove) {
        isDrag(ev);
    }
    if (item == m_symbol1 || item == m_symbol2) {
        updateSymbolOffset(ev->type() == QEvent::GraphicsSceneMouseRelease && hasDragMoved());
    }
    else if (item == m_line) {
        if (ev->type() == QEvent::GraphicsSceneMouseRelease) {
            // A click is not a move. Every release used to end in
            // "Move section line": the section was given the line's
            // points again and recomputed, for a click that selected
            // it. Short of a drag (isDrag) the line goes back.
            if (!isDrag(ev) || this->pos() == oldPos) {
                this->setPos(oldPos);
                return;
            }
            // The two ends, also of a line that shows no marks at them
            // (SectionLineMarks off, when there are no change points
            // to move and this read past the end of an empty vector).
            TechDraw::ChangePointVector points = m_changePointData;
            if (points.size() < 2) {
                if (pathMode()) {
                    this->setPos(oldPos);
                    return;
                }
                QPointF start = Rez::appX(m_start);
                QPointF end = Rez::appX(m_end);
                QPointF dir = DrawUtil::normalize(end - start);
                points.clear();
                points.emplace_back(start, -dir, dir);
                points.emplace_back(end, -dir, dir);
            }
            auto offset = Rez::appX(this->pos()) - Rez::appX(oldPos);
            for (auto &point : points)
                point.setLocation(point.getLocation() + offset);
            if (!m_changePointData.empty())
                m_changePointData = points;
            if (!pathMode()) {
                setEnds(Rez::guiX(points[0].getLocation()),
                        Rez::guiX(points[1].getLocation()));
            }
            this->setPos(QPointF(0, 0));
            draw();
            doneMoving(QT_TRANSLATE_NOOP("Command", "Move section line"), points);
        }
    }
    else if (auto pointItem = qgraphicsitem_cast<QGIEdge*>(item)) {
        int index = pointItem->getProjIndex();
        int count = static_cast<int>(m_changePointData.size());
        if (index >= 0 && index < count) {
            const bool released = ev->type() == QEvent::GraphicsSceneMouseRelease;
            if (!m_markDragging) {
                m_markDragging = true;
                m_changePointsAtPress = m_changePointData;
            }
            if (released) {
                m_markDragging = false;
                if (!isDrag(ev)) {
                    // a click on the mark, or the hand shaking over it:
                    // as it was, and nothing for the section to do
                    m_changePointData = m_changePointsAtPress;
                    followChangePoints();
                    draw();
                    return;
                }
            }
            int preIdx = index==0 ? count-1 : index-1;
            int postIdx = index==count-1 ? 0 : index+1;
            Base::Vector3d pos = DrawUtil::toVector3d(Rez::appX(pointItem->pos()));
            auto &point = m_changePointData[index];
            auto &prePoint = m_changePointData[preIdx];
            auto &postPoint = m_changePointData[postIdx];
            if (count == 2) {
                // Means it's a simple line with only two points. We shall
                // rotate around middle point with fixed length.
                Base::Vector3d pos0 = DrawUtil::toVector3d(Rez::appX(oldPos));
                Base::Vector3d pos1 = DrawUtil::toVector3d(postPoint.getLocation());
                auto mid = (pos1+pos0)/2;
                auto dir = postIdx<index ? mid-pos : pos-mid;
                dir.Normalize();

                double length = Base::Distance(mid, pos0);
                pos = mid + dir * length;
                pos1 = mid - dir * length;

                postPoint.setLocation(DrawUtil::toQPointF(pos1));
            }
            point.setLocation(DrawUtil::toQPointF(pos));
            point.setPreDirection(DrawUtil::normalize(point.getLocation() - prePoint.getLocation()));
            point.setPostDirection(DrawUtil::normalize(postPoint.getLocation() - point.getLocation()));
            prePoint.setPostDirection(-point.getPreDirection());
            postPoint.setPreDirection(-point.getPostDirection());
            followChangePoints();
            oldPos = pointItem->pos();
            if (!released)
                draw();
            else
                doneMoving(QT_TRANSLATE_NOOP("Command", "Rotate section line"),
                           m_changePointData);
        }
    }
}

void QGISectionLine::setSymbolOffsets(const QPointF &p1, const QPointF &p2)
{
    if (p1 == m_symbolOffset1 || p2 == m_symbolOffset2)
        return;
    m_symbolOffset1 = p1;
    m_symbolOffset2 = p2;
    makeSymbols();
    update();
}

void QGISectionLine::setLinePen(QPen isoPen)
{
    m_pen = isoPen;
    // Style rides the pen; setTools() forwards both to the line edge.
    m_styleCurrent = isoPen.style();
}
