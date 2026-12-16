/***************************************************************************
 *   Copyright (c) 2018 WandererFan <wandererfan@gmail.com>                *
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
#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <QGraphicsPathItem>
# include <QGraphicsScene>
# include <QLabel>
# include <QMouseEvent>
# include <QPainter>
# include <QStyleOptionButton>
# include <QTimer>
# include <QTreeWidget>
#endif // #ifndef _PreComp_

#include <Base/Console.h>
#include <App/Document.h>
#include <Base/Tools.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Selection.h>
#include <Gui/ViewProvider.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/CenterLine.h>
#include <Mod/TechDraw/App/Geometry.h>
#include <Mod/TechDraw/App/LineGenerator.h>
#include <Mod/TechDraw/App/Preferences.h>


#include "TaskLineDecor.h"
#include "ui_TaskLineDecor.h"
#include "ui_TaskRestoreLines.h"
#include "PathBuilder.h"
#include "PreferencesGui.h"
#include "QGIView.h"
#include "QGIViewPart.h"
#include "ViewProviderViewPart.h"
#include "DrawGuiUtil.h"


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

namespace
{
//! the dialog's own drawing of an edge the pointer is over in the list: in
//! the preselection colour, above the page, never picked
class LineHoverPath : public QGraphicsPathItem
{
public:
    enum {Type = QGraphicsItem::UserType + 179};
    explicit LineHoverPath(const QPainterPath& path) : QGraphicsPathItem(path)
    {
        QPen pen(PreferencesGui::preselectQColor());
        pen.setCosmetic(true);
        pen.setWidthF(3.0);
        setPen(pen);
        setZValue(10000.0);
        setAcceptedMouseButtons(Qt::NoButton);
        setAcceptHoverEvents(false);
    }
    int type() const override { return Type; }
};

std::string geomRecord(const std::string& tag) { return "g:" + tag; }

//! whether a view draws a projected edge of its class at all
bool classShown(TechDraw::DrawViewPart* view, TechDraw::BaseGeomPtr geom)
{
    const auto edgeClass = geom->getClassOfEdge();
    if (geom->getHlrVisible()) {
        return edgeClass == ecHARD || edgeClass == ecOUTLINE
            || (edgeClass == ecSMOOTH && view->SmoothVisible.getValue())
            || (edgeClass == ecSEAM && view->SeamVisible.getValue())
            || (edgeClass == ecUVISO && view->IsoVisible.getValue());
    }
    return ((edgeClass == ecHARD || edgeClass == ecOUTLINE) && view->HardHidden.getValue())
        || (edgeClass == ecSMOOTH && view->SmoothHidden.getValue())
        || (edgeClass == ecSEAM && view->SeamHidden.getValue())
        || (edgeClass == ecUVISO && view->IsoHidden.getValue());
}
}   // namespace

//////////////////////////////////////////////////////////////////////////////

LineListHeader::LineListHeader(QWidget* parent) : QHeaderView(Qt::Horizontal, parent)
{
    setSectionsClickable(true);
    setMouseTracking(true);
}

void LineListHeader::setCheckState(Qt::CheckState state)
{
    if (m_state != state) {
        m_state = state;
        viewport()->update();
    }
}

void LineListHeader::paintSection(QPainter* painter, const QRect& rect, int logicalIndex) const
{
    painter->save();
    QHeaderView::paintSection(painter, rect, logicalIndex);
    painter->restore();
    if (logicalIndex != 0) {
        return;
    }
    QStyleOptionButton option;
    const int side = style()->pixelMetric(QStyle::PM_IndicatorWidth, nullptr, this);
    option.rect = QRect(rect.x() + 4, rect.y() + (rect.height() - side) / 2, side, side);
    option.state = QStyle::State_Enabled;
    option.state |= m_state == Qt::Checked ? QStyle::State_On
        : m_state == Qt::PartiallyChecked   ? QStyle::State_NoChange
                                            : QStyle::State_Off;
    style()->drawPrimitive(QStyle::PE_IndicatorCheckBox, &option, painter, this);
}

void LineListHeader::mousePressEvent(QMouseEvent* event)
{
    if (event->button() == Qt::LeftButton
        && logicalIndexAt(event->position().toPoint()) == 0) {
        Q_EMIT toggled();
        event->accept();
        return;
    }
    QHeaderView::mousePressEvent(event);
}

bool LineListHeader::viewportEvent(QEvent* event)
{
    switch (event->type()) {
        case QEvent::Enter:
        case QEvent::HoverEnter:
        case QEvent::MouseMove:
        case QEvent::HoverMove:
            Q_EMIT hovered(true);
            break;
        case QEvent::Leave:
        case QEvent::HoverLeave:
            Q_EMIT hovered(false);
            break;
        default:
            break;
    }
    return QHeaderView::viewportEvent(event);
}

//////////////////////////////////////////////////////////////////////////////

bool TaskLineDecor::LineKey::operator==(const LineKey& other) const
{
    return kind == other.kind && tag == other.tag && name == other.name
        && signature == other.signature;
}

TaskLineDecor::TaskLineDecor(
    const std::vector<std::pair<TechDraw::DrawViewPart*, std::vector<std::string>>>& views) :
    Gui::SelectionObserver(true),
    ui(new Ui_TaskLineDecor),
    m_apply(true)
{
    m_lineGenerator = new TechDraw::LineGenerator;
    ui->setupUi(this);

    for (auto& [view, edges] : views) {
        if (!view || !view->isAttachedToDocument()) {
            continue;
        }
        if (!m_doc) {
            m_doc = view->getDocument();
            attachDocument(m_doc);
        }
        if (view->getDocument() != m_doc) {
            continue;
        }
        ViewLines& lines = visit(view);
        for (auto& e : edges) {
            if (e.empty() || DrawUtil::getGeomTypeFromName(e) != "Edge") {
                continue;
            }
            LineKey key = keyOf(view, DrawUtil::getIndexFromName(e));
            if (key.kind >= 0) {
                setChecked(lines, key, true);
            }
        }
    }

    getDefaults();
    initUi();

    connect(ui->cb_Style, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskLineDecor::onStyleChanged);
    connect(ui->cc_Color, &ColorButton::changed, this, &TaskLineDecor::onColorChanged);
    connect(ui->dsb_Weight, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskLineDecor::onWeightChanged);
    connect(ui->cb_Visible, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskLineDecor::onVisibleChanged);
    connect(m_list, &QTreeWidget::itemChanged, this, &TaskLineDecor::onItemChanged);
    connect(m_header, &LineListHeader::toggled, this, &TaskLineDecor::onHeaderToggled);
    connect(m_header, &LineListHeader::hovered, this, &TaskLineDecor::onHeaderHovered);

    if (!m_views.empty()) {
        showView(m_views.front().name);
    }
}

TaskLineDecor::~TaskLineDecor()
{
    clearHover();
    delete m_lineGenerator;
}

void TaskLineDecor::initUi()
{
    // the list of the view's lines, in the place of the line numbers
    ui->label_10->hide();
    ui->le_Lines->hide();
    m_list = new QTreeWidget(this);
    m_list->setObjectName(QStringLiteral("tw_Lines"));
    m_header = new LineListHeader(m_list);
    m_header->setObjectName(QStringLiteral("hv_Lines"));
    m_list->setHeader(m_header);
    m_list->setRootIsDecorated(false);
    m_list->setUniformRowHeights(true);
    m_list->setSelectionMode(QAbstractItemView::NoSelection);
    m_list->setMouseTracking(true);
    m_list->viewport()->installEventFilter(this);
    m_list->setColumnCount(6);
    m_list->setHeaderLabels({QStringLiteral("      ") + tr("Line"), tr("Kind"), tr("Style"),
                             tr("Weight"), tr("Color"), tr("Shown")});
    m_list->setMinimumHeight(160);
    m_notice = new QLabel(this);
    m_notice->setObjectName(QStringLiteral("l_LinesNotice"));
    m_notice->setWordWrap(true);
    m_notice->hide();
    ui->verticalLayout->insertWidget(1, m_list, 1);
    ui->verticalLayout->insertWidget(2, m_notice);

    ui->cc_Color->setColor(m_color.asValue<QColor>());
    ui->dsb_Weight->setValue(m_weight);
    ui->dsb_Weight->setSingleStep(0.1);
    ui->cb_Visible->setCurrentIndex(m_visible);

    // line numbering starts at 1, not 0
    DrawGuiUtil::loadLineStyleChoices(ui->cb_Style, m_lineGenerator);
    if (ui->cb_Style->count() >= m_lineNumber ) {
        ui->cb_Style->setCurrentIndex(m_lineNumber - 1);
    }
}

void TaskLineDecor::getDefaults()
{
    m_style = Qt::SolidLine;
    m_color = LineFormat::getDefEdgeColor();
    m_weight = LineFormat::getDefEdgeWidth();
    m_visible = true;
    m_lineNumber = 1;

    // the fields start as the first picked line looks
    if (m_views.empty() || m_views.front().checked.empty()) {
        return;
    }
    TechDraw::DrawViewPart* view = viewOf(m_views.front());
    if (!view) {
        return;
    }
    int index = indexOf(view, m_views.front().checked.front());
    if (index < 0) {
        return;
    }
    LineFormat lf = lookOf(view, index);
    m_style = lf.m_style;
    m_color = lf.m_color;
    m_weight = lf.m_weight;
    m_visible = lf.m_visible;
    m_lineNumber = lf.getLineNumber();
}

TechDraw::DrawViewPart* TaskLineDecor::viewOf(const ViewLines& lines) const
{
    if (!m_doc || m_gone) {
        return nullptr;
    }
    return dynamic_cast<TechDraw::DrawViewPart*>(m_doc->getObject(lines.name.c_str()));
}

TechDraw::DrawViewPart* TaskLineDecor::currentView() const
{
    for (auto& lines : m_views) {
        if (lines.name == m_current) {
            return viewOf(lines);
        }
    }
    return nullptr;
}

TaskLineDecor::ViewLines* TaskLineDecor::linesOf(const std::string& name)
{
    for (auto& lines : m_views) {
        if (lines.name == name) {
            return &lines;
        }
    }
    return nullptr;
}

TaskLineDecor::ViewLines& TaskLineDecor::visit(TechDraw::DrawViewPart* view)
{
    const std::string name = view->getNameInDocument();
    if (ViewLines* found = linesOf(name)) {
        return *found;
    }
    ViewLines lines;
    lines.name = name;
    lines.drawn = view->getGeometryObject(true).get();
    m_views.push_back(lines);
    // a making of the view, on whatever thread: its lines read again here
    m_painted[name] = view->signalGuiPaint.connect([this, name](const TechDraw::DrawView*) {
        QMetaObject::invokeMethod(this, [this, name]() { geometryChanged(name); },
                                  Qt::QueuedConnection);
    });
    return m_views.back();
}

void TaskLineDecor::showView(const std::string& name)
{
    ViewLines* lines = linesOf(name);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    clearHover();
    const bool moved = m_current != name;
    m_current = name;
    ui->le_View->setText(QString::fromStdString(view->Label.getStrValue()));
    geometryChanged(name);
    fillList();
    if (moved) {
        Q_EMIT currentViewChanged();
    }
}

TaskLineDecor::LineKey TaskLineDecor::keyOf(TechDraw::DrawViewPart* view, int index) const
{
    LineKey key;
    key.kind = -1;
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    if (index < 0 || index >= int(edges.size()) || !edges.at(index)) {
        return key;
    }
    BaseGeomPtr geom = edges.at(index);
    if (geom->getCosmetic()) {
        if (geom->source() == SourceType::COSEDGE) {
            key.kind = 1;
        }
        else if (geom->source() == SourceType::CENTERLINE) {
            key.kind = 2;
        }
        key.tag = geom->getCosmeticTag();
        return key;
    }
    const std::string subName = DrawUtil::makeGeomName("Edge", index);
    key.kind = 0;
    key.name = view->getGeometryName(subName);
    key.signature = view->geometrySignature(subName);
    return key;
}

int TaskLineDecor::indexOf(TechDraw::DrawViewPart* view, const LineKey& key) const
{
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    if (key.kind == 1 || key.kind == 2) {
        const int source = key.kind == 1 ? SourceType::COSEDGE : SourceType::CENTERLINE;
        for (int i = 0; i < int(edges.size()); i++) {
            if (edges.at(i) && edges.at(i)->getCosmetic() && edges.at(i)->source() == source
                && edges.at(i)->getCosmeticTag() == key.tag) {
                return i;
            }
        }
        return -1;
    }
    if (key.kind != 0) {
        return -1;
    }
    auto projected = [&edges](int i) {
        return i >= 0 && i < int(edges.size()) && edges.at(i) && !edges.at(i)->getCosmetic();
    };
    // as a line format is found again (CosmeticExtension::syncGeomFormatNames):
    // by its name where its geometry agrees, else by its geometry alone
    int byName = -1;
    if (!key.name.empty()) {
        const std::string found = view->getGeometryReference(key.name);
        if (!found.empty()) {
            byName = DrawUtil::getIndexFromName(found);
        }
    }
    if (projected(byName)
        && (key.signature.empty()
            || view->signatureMatches(view->geometrySignature(DrawUtil::makeGeomName("Edge", byName)),
                                      key.signature))) {
        return byName;
    }
    if (!key.signature.empty()) {
        const int byKey = view->findByKey("Edge", view->geometryKey(key.signature));
        if (projected(byKey)) {
            return byKey;
        }
    }
    if (projected(byName) && TechDraw::DrawViewPart::nameFollowsItsElement(key.name)) {
        return byName;
    }
    return -1;
}

bool TaskLineDecor::isChecked(const ViewLines& lines, const LineKey& key) const
{
    TechDraw::DrawViewPart* view = viewOf(lines);
    if (!view) {
        return false;
    }
    const int index = indexOf(view, key);
    if (index < 0) {
        return false;
    }
    for (auto& k : lines.checked) {
        if (k == key || indexOf(view, k) == index) {
            return true;
        }
    }
    return false;
}

void TaskLineDecor::setChecked(ViewLines& lines, const LineKey& key, bool on)
{
    TechDraw::DrawViewPart* view = viewOf(lines);
    if (!view) {
        return;
    }
    const int index = indexOf(view, key);
    auto& keys = lines.checked;
    keys.erase(std::remove_if(keys.begin(), keys.end(),
                              [&](const LineKey& k) { return k == key || indexOf(view, k) == index; }),
               keys.end());
    if (on && index >= 0) {
        keys.push_back(key);
    }
}

void TaskLineDecor::fillList()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    m_filling = true;
    m_list->clear();
    if (view) {
        std::set<int> checked;
        for (auto& k : lines->checked) {
            checked.insert(indexOf(view, k));
        }
        const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
        QList<QTreeWidgetItem*> items;
        for (int i = 0; i < int(edges.size()); i++) {
            if (!edges.at(i)) {
                continue;
            }
            auto item = new QTreeWidgetItem();
            item->setFlags(Qt::ItemIsEnabled | Qt::ItemIsUserCheckable);
            item->setData(0, Qt::UserRole, i);
            item->setText(0, QString::fromStdString(DrawUtil::makeGeomName("Edge", i)));
            item->setCheckState(0, checked.count(i) ? Qt::Checked : Qt::Unchecked);
            items.append(item);
        }
        m_list->addTopLevelItems(items);
    }
    m_filling = false;
    refreshRows();
}

void TaskLineDecor::refreshRows()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    m_filling = true;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        const int i = item->data(0, Qt::UserRole).toInt();
        if (i < 0 || i >= int(edges.size()) || !edges.at(i)) {
            continue;
        }
        BaseGeomPtr geom = edges.at(i);
        QString kind;
        bool shown = true;
        if (geom->getCosmetic()) {
            kind = geom->source() == SourceType::CENTERLINE ? tr("center line") : tr("cosmetic line");
        }
        else {
            kind = geom->getHlrVisible() ? tr("visible edge") : tr("hidden edge");
            shown = classShown(view, geom);
        }
        const LineFormat lf = lookOf(view, i);
        shown = shown && lf.m_visible;
        item->setText(1, kind);
        // the style the page draws it in: a hidden edge takes the hidden line
        // style whatever its format says (QGIViewPart::drawViewPart)
        const int number = !geom->getCosmetic() && !geom->getHlrVisible()
            ? Preferences::HiddenLineStyle()
            : lf.getLineNumber();
        item->setText(2, number >= 1 && number <= ui->cb_Style->count()
                             ? ui->cb_Style->itemText(number - 1)
                             : QString::number(number));
        item->setText(3, QStringLiteral("%1 mm").arg(lf.m_weight, 0, 'f', 2));
        QPixmap swatch(16, 12);
        swatch.fill(lf.m_color.asValue<QColor>());
        item->setIcon(4, QIcon(swatch));
        item->setText(4, lf.m_color.asValue<QColor>().name());
        item->setText(5, shown ? tr("yes") : tr("no"));
    }
    m_filling = false;
    for (int c = 0; c < m_list->columnCount(); c++) {
        m_list->resizeColumnToContents(c);
    }
    syncHeader();
}

void TaskLineDecor::syncHeader()
{
    int on = 0;
    const int all = m_list->topLevelItemCount();
    for (int row = 0; row < all; row++) {
        if (m_list->topLevelItem(row)->checkState(0) == Qt::Checked) {
            on++;
        }
    }
    m_header->setCheckState(on == 0 ? Qt::Unchecked
                            : on == all ? Qt::Checked
                                        : Qt::PartiallyChecked);
}

void TaskLineDecor::onItemChanged(QTreeWidgetItem* item, int column)
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (m_filling || column != 0 || !view) {
        return;
    }
    LineKey key = keyOf(view, item->data(0, Qt::UserRole).toInt());
    if (key.kind < 0) {
        return;
    }
    setChecked(*lines, key, item->checkState(0) == Qt::Checked);
    preview(*lines);
    refreshRows();
}

void TaskLineDecor::onHeaderToggled()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    const bool on = m_header->checkState() != Qt::Checked;
    lines->checked.clear();
    m_filling = true;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        item->setCheckState(0, on ? Qt::Checked : Qt::Unchecked);
        if (on) {
            LineKey key = keyOf(view, item->data(0, Qt::UserRole).toInt());
            if (key.kind >= 0) {
                lines->checked.push_back(key);
            }
        }
    }
    m_filling = false;
    preview(*lines);
    refreshRows();
}

void TaskLineDecor::onHeaderHovered(bool over)
{
    if (!over) {
        clearHover();
        return;
    }
    if (!m_hover.empty()) {
        return;
    }
    std::vector<int> indexes;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        if (m_list->topLevelItem(row)->checkState(0) == Qt::Checked) {
            indexes.push_back(m_list->topLevelItem(row)->data(0, Qt::UserRole).toInt());
        }
    }
    showHover(indexes);
}

bool TaskLineDecor::eventFilter(QObject* watched, QEvent* event)
{
    if (m_list && watched == m_list->viewport()) {
        if (event->type() == QEvent::MouseMove || event->type() == QEvent::HoverMove) {
            QPoint pos = event->type() == QEvent::MouseMove
                ? static_cast<QMouseEvent*>(event)->position().toPoint()
                : static_cast<QHoverEvent*>(event)->position().toPoint();
            QTreeWidgetItem* item = m_list->itemAt(pos);
            const int index = item ? item->data(0, Qt::UserRole).toInt() : -1;
            if (index < 0) {
                clearHover();
            }
            else if (m_hoverIndex != index) {
                showHover({index});
            }
            m_hoverIndex = index;
        }
        else if (event->type() == QEvent::Leave || event->type() == QEvent::HoverLeave) {
            clearHover();
        }
    }
    return QWidget::eventFilter(watched, event);
}

void TaskLineDecor::showHover(const std::vector<int>& indexes)
{
    clearHover();
    TechDraw::DrawViewPart* view = currentView();
    auto vp = view ? dynamic_cast<ViewProviderViewPart*>(QGIView::getViewProvider(view)) : nullptr;
    auto qview = vp ? dynamic_cast<QGIViewPart*>(vp->getQView()) : nullptr;
    if (!qview || !qview->scene()) {
        return;
    }
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    PathBuilder builder(qview);
    const double rotation = view->Rotation.getValue();
    m_hoverScene = qview->scene();
    for (int i : indexes) {
        if (i < 0 || i >= int(edges.size()) || !edges.at(i)) {
            continue;
        }
        QPainterPath path = qview->mapToScene(builder.geomToPainterPath(edges.at(i), rotation));
        auto item = new LineHoverPath(path);
        m_hoverScene->addItem(item);
        m_hover.push_back(item);
    }
}

void TaskLineDecor::clearHover()
{
    if (m_hoverScene) {
        for (QGraphicsItem* item : m_hover) {
            m_hoverScene->removeItem(item);
            delete item;
        }
    }
    // a scene gone took its items with it
    m_hover.clear();
    m_hoverIndex = -1;
}

void TaskLineDecor::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (msg.Type != Gui::SelectionChanges::AddSelection || !m_doc || m_gone || m_closed
        || !msg.pDocName || m_doc->getName() != std::string(msg.pDocName)) {
        return;
    }
    // taken up after the pick is done: the page may be pressing the edge
    // now, and a view drawn again in the middle of that deletes it
    const std::string doc = msg.pDocName;
    const std::string name = msg.pObjectName ? msg.pObjectName : "";
    const std::string subName = msg.pSubName ? msg.pSubName : "";
    QTimer::singleShot(0, this, [this, doc, name, subName]() { takePick(doc, name, subName); });
}

void TaskLineDecor::takePick(const std::string& doc, const std::string& name,
                             const std::string& subName)
{
    if (!m_doc || m_gone || m_closed) {
        return;
    }
    App::DocumentObject* obj = m_doc->getObject(name.c_str());
    TechDraw::DrawViewPart* view = DrawGuiUtil::viewPartOf(obj);
    if (!view) {
        return;
    }
    if (view != currentView()) {
        visit(view);
        showView(view->getNameInDocument());
    }
    // the view picked whole names no element
    if (obj == view && !subName.empty() && DrawUtil::getGeomTypeFromName(subName) == "Edge") {
        checkByName(subName);
    }
    // the pick is the dialog's: the selection is left as it was
    Gui::Selection().rmvSelection(doc.c_str(), name.c_str(), subName.c_str());
}

void TaskLineDecor::checkByName(const std::string& subName)
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    const int index = DrawUtil::getIndexFromName(subName);
    LineKey key = keyOf(view, index);
    if (key.kind < 0) {
        return;
    }
    if (!isChecked(*lines, key)) {
        setChecked(*lines, key, true);
        preview(*lines);
    }
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        if (item->data(0, Qt::UserRole).toInt() == index) {
            m_filling = true;
            item->setCheckState(0, Qt::Checked);
            m_filling = false;
            m_list->scrollToItem(item);
            m_list->setCurrentItem(item);
            break;
        }
    }
    refreshRows();
}

void TaskLineDecor::geometryChanged(const std::string& name)
{
    ViewLines* lines = linesOf(name);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (m_closed || !view || view->waitingForResult()) {
        return;
    }
    const void* drawn = view->getGeometryObject(true).get();
    if (drawn == lines->drawn) {
        return;
    }
    lines->drawn = drawn;
    // the checked lines found again on the drawing as it is now, each keyed
    // afresh; one not found is dropped, never taken for another
    std::vector<LineKey> kept;
    int lost = 0;
    for (auto& k : lines->checked) {
        const int index = indexOf(view, k);
        LineKey now = index >= 0 ? keyOf(view, index) : LineKey();
        if (index < 0 || now.kind < 0) {
            lost++;
            continue;
        }
        kept.push_back(now);
    }
    lines->checked = kept;
    preview(*lines);
    if (lost > 0) {
        m_notice->setText(tr("%n checked line(s) of %1 went in the recompute and are no longer checked.",
                             "", lost)
                              .arg(QString::fromStdString(view->Label.getStrValue())));
        m_notice->show();
    }
    if (name == m_current) {
        clearHover();
        fillList();
    }
}

void TaskLineDecor::slotDeletedObject(const App::DocumentObject& obj)
{
    if (m_gone) {
        return;
    }
    const char* name = obj.getNameInDocument();
    if (!name || !linesOf(name)) {
        return;
    }
    if (name == m_current) {
        // the view the list is on went (an undo of its making, a delete):
        // the dialog goes, the others put back as they were
        clearHover();
        m_list->clear();
        for (auto& lines : m_views) {
            if (lines.name != m_current) {
                putBack(lines);
            }
        }
        m_views.clear();
        m_painted.clear();
        m_gone = true;
        Q_EMIT lostItsView();
        return;
    }
    m_painted.erase(name);
    m_views.erase(std::remove_if(m_views.begin(), m_views.end(),
                                 [name](const ViewLines& l) { return l.name == name; }),
                  m_views.end());
}

// ---- the look

TechDraw::LineFormat TaskLineDecor::lookOf(TechDraw::DrawViewPart* view, int index) const
{
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    if (index >= 0 && index < int(edges.size()) && edges.at(index)) {
        BaseGeomPtr geom = edges.at(index);
        if (geom->getCosmetic()) {
            if (geom->source() == SourceType::COSEDGE) {
                if (auto ce = view->getCosmeticEdge(geom->getCosmeticTag())) {
                    return ce->m_format;
                }
            }
            else if (geom->source() == SourceType::CENTERLINE) {
                if (auto cl = view->getCenterLine(geom->getCosmeticTag())) {
                    return cl->m_format;
                }
            }
        }
        else if (auto gf = view->getGeomFormatBySelection(index)) {
            return gf->m_format;
        }
    }
    auto vp = dynamic_cast<ViewProviderViewPart*>(QGIView::getViewProvider(view));
    LineFormat lf(Qt::SolidLine, vp ? vp->LineWidth.getValue() : LineFormat::getDefEdgeWidth(),
                  LineFormat::getDefEdgeColor(), true);
    lf.setLineNumber(1);
    return lf;
}

TechDraw::LineFormat* TaskLineDecor::formatOf(TechDraw::DrawViewPart* view, const LineKey& key,
                                              std::string* record, bool make, ViewLines* lines)
{
    if (key.kind == 1) {
        if (auto ce = view->getCosmeticEdge(key.tag)) {
            *record = "c:" + key.tag;
            return &ce->m_format;
        }
        return nullptr;
    }
    if (key.kind == 2) {
        if (auto cl = view->getCenterLine(key.tag)) {
            *record = "l:" + key.tag;
            return &cl->m_format;
        }
        return nullptr;
    }
    const int index = indexOf(view, key);
    if (index < 0) {
        return nullptr;
    }
    if (auto gf = view->getGeomFormatBySelection(index)) {
        *record = geomRecord(gf->getTagAsString());
        return &gf->m_format;
    }
    if (!make) {
        return nullptr;
    }
    TechDraw::GeomFormat made(index, lookOf(view, index));
    const std::string tag = view->addGeomFormat(&made);
    if (lines) {
        lines->created.insert(tag);
    }
    auto gf = view->getGeomFormat(tag);
    if (!gf) {
        return nullptr;
    }
    *record = geomRecord(tag);
    return &gf->m_format;
}

void TaskLineDecor::remember(ViewLines& lines, const std::string& record, const LineFormat& lf)
{
    lines.originals.emplace(record, lf);
}

bool TaskLineDecor::anyFieldChanged() const
{
    return m_styleSet || m_colorSet || m_weightSet || m_visibleSet;
}

void TaskLineDecor::target(LineFormat& lf) const
{
    if (m_styleSet) {
        lf.setLineNumber(m_lineNumber);
    }
    if (m_colorSet) {
        lf.m_color = m_color;
    }
    if (m_weightSet) {
        lf.m_weight = m_weight;
    }
    if (m_visibleSet) {
        lf.m_visible = m_visible;
    }
}

//! the record of a format by its key in originals, null if it is gone
static TechDraw::LineFormat* recordOf(TechDraw::DrawViewPart* view, const std::string& record)
{
    const std::string tag = record.substr(2);
    switch (record.front()) {
        case 'g':
            if (auto gf = view->getGeomFormat(tag)) {
                return &gf->m_format;
            }
            break;
        case 'c':
            if (auto ce = view->getCosmeticEdge(tag)) {
                return &ce->m_format;
            }
            break;
        case 'l':
            if (auto cl = view->getCenterLine(tag)) {
                return &cl->m_format;
            }
            break;
        default:
            break;
    }
    return nullptr;
}

void TaskLineDecor::preview(ViewLines& lines)
{
    TechDraw::DrawViewPart* view = viewOf(lines);
    if (!view) {
        return;
    }
    // the changed fields on every checked line; every other line the dialog
    // has touched as it was
    std::set<std::string> touched;
    if (anyFieldChanged()) {
        const std::vector<LineKey> keys = lines.checked;
        for (auto& key : keys) {
            std::string record;
            LineFormat* lf = formatOf(view, key, &record, true, &lines);
            if (!lf) {
                continue;
            }
            remember(lines, record, *lf);
            *lf = lines.originals.at(record);
            target(*lf);
            touched.insert(record);
        }
    }
    std::vector<std::string> dropped;
    for (auto& [record, original] : lines.originals) {
        if (touched.count(record)) {
            continue;
        }
        const std::string tag = record.substr(2);
        if (record.front() == 'g' && lines.created.count(tag)) {
            if (view->getGeomFormat(tag)) {
                view->removeGeomFormat(tag);
            }
            lines.created.erase(tag);
            dropped.push_back(record);
            continue;
        }
        if (LineFormat* lf = recordOf(view, record)) {
            *lf = original;
        }
    }
    for (auto& record : dropped) {
        lines.originals.erase(record);
    }
    view->requestPaint();
}

void TaskLineDecor::suspendPreview()
{
    // the drawing as it was before the dialog: what is restored next is
    // then the look each line goes back to
    for (auto& lines : m_views) {
        putBack(lines);
    }
}

void TaskLineDecor::dropped()
{
    if (m_closed) {
        return;
    }
    clearHover();
    stopListening();
    if (m_doc && !m_gone) {
        for (auto& lines : m_views) {
            putBack(lines);
        }
    }
}

void TaskLineDecor::resumePreview()
{
    if (!m_closed) {
        previewAll();
    }
}

void TaskLineDecor::previewAll()
{
    for (auto& lines : m_views) {
        preview(lines);
    }
    refreshRows();
}

void TaskLineDecor::putBack(ViewLines& lines)
{
    TechDraw::DrawViewPart* view = viewOf(lines);
    if (!view) {
        return;
    }
    for (auto& [record, original] : lines.originals) {
        const std::string tag = record.substr(2);
        if (record.front() == 'g' && lines.created.count(tag)) {
            if (view->getGeomFormat(tag)) {
                view->removeGeomFormat(tag);
            }
            continue;
        }
        if (LineFormat* lf = recordOf(view, record)) {
            *lf = original;
        }
    }
    lines.originals.clear();
    lines.created.clear();
    view->requestPaint();
}

void TaskLineDecor::commit()
{
    if (!anyFieldChanged()) {
        for (auto& lines : m_views) {
            putBack(lines);
        }
        return;
    }
    // what each checked line is to look like, by the edge it is now
    struct Final
    {
        std::string name;
        std::map<int, LineFormat> geoms;               // by edge number
        std::map<std::string, LineFormat> cosmetics;   // by tag
        std::map<std::string, LineFormat> centres;     // by tag
    };
    std::vector<Final> finals;
    for (auto& lines : m_views) {
        TechDraw::DrawViewPart* view = viewOf(lines);
        if (!view) {
            continue;
        }
        Final f;
        f.name = lines.name;
        for (auto& key : lines.checked) {
            const int index = indexOf(view, key);
            if (index < 0) {
                continue;
            }
            // the look before the dialog, the changed fields on it
            LineFormat lf = lookOf(view, index);
            std::string record;
            if (formatOf(view, key, &record, false, nullptr)) {
                auto it = lines.originals.find(record);
                if (it != lines.originals.end()) {
                    lf = it->second;
                }
            }
            target(lf);
            if (key.kind == 0) {
                f.geoms[index] = lf;
            }
            else if (key.kind == 1) {
                f.cosmetics[key.tag] = lf;
            }
            else {
                f.centres[key.tag] = lf;
            }
        }
        finals.push_back(f);
    }
    // the drawing as it was before the dialog, so the step keeps that
    for (auto& lines : m_views) {
        putBack(lines);
    }

    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Change Appearance of Lines"));
    for (auto& f : finals) {
        auto view = dynamic_cast<TechDraw::DrawViewPart*>(m_doc->getObject(f.name.c_str()));
        if (!view) {
            continue;
        }
        if (!f.geoms.empty()) {
            std::vector<TechDraw::GeomFormat*> formats;
            for (auto gf : view->GeomFormats.getValues()) {
                formats.push_back(gf->clone());
            }
            for (auto& [index, lf] : f.geoms) {
                TechDraw::GeomFormat* found = nullptr;
                for (auto gf : formats) {
                    if (gf->m_geomIndex == index) {
                        found = gf;
                        break;
                    }
                }
                if (!found) {
                    const std::string subName = DrawUtil::makeGeomName("Edge", index);
                    found = new TechDraw::GeomFormat(index, lf);
                    found->m_geomName = view->getGeometryName(subName);
                    found->m_geomSignature = view->geometrySignature(subName);
                    formats.push_back(found);
                }
                found->m_format = lf;
                // edited on this edge: the user has seen which edge it is on
                found->m_placedByNumber = false;
            }
            view->GeomFormats.setValues(formats);
            for (auto gf : formats) {
                delete gf;
            }
        }
        if (!f.cosmetics.empty()) {
            // records of their own, so the step keeps the ones before
            std::vector<TechDraw::CosmeticEdge*> edges;
            for (auto ce : view->CosmeticEdges.getValues()) {
                auto copy = ce->clone();
                auto it = f.cosmetics.find(ce->getTagAsString());
                if (it != f.cosmetics.end()) {
                    copy->m_format = it->second;
                }
                edges.push_back(copy);
            }
            view->CosmeticEdges.setValues(edges);
        }
        if (!f.centres.empty()) {
            std::vector<TechDraw::CenterLine*> centres;
            for (auto cl : view->CenterLines.getValues()) {
                auto copy = cl->clone();
                auto it = f.centres.find(cl->getTagAsString());
                if (it != f.centres.end()) {
                    copy->m_format = it->second;
                }
                centres.push_back(copy);
            }
            view->CenterLines.setValues(centres);
        }
        view->requestPaint();
    }
    Gui::Command::commitCommand();
}

void TaskLineDecor::stopListening()
{
    // closed: picks, makings and deletions are no longer the dialog's
    m_closed = true;
    detachSelection();
    detachDocument();
    m_painted.clear();
}

void TaskLineDecor::onStyleChanged()
{
    m_lineNumber = ui->cb_Style->currentIndex() + 1;
    m_styleSet = true;
    previewAll();
}

void TaskLineDecor::onColorChanged()
{
    m_color.setValue<QColor>(ui->cc_Color->color());
    m_colorSet = true;
    previewAll();
}

void TaskLineDecor::onWeightChanged()
{
    m_weight = ui->dsb_Weight->value().getValue();
    m_weightSet = true;
    previewAll();
}

void TaskLineDecor::onVisibleChanged()
{
    m_visible = ui->cb_Visible->currentIndex();
    m_visibleSet = true;
    previewAll();
}

bool TaskLineDecor::accept()
{
    clearHover();
    stopListening();
    if (m_doc && !m_gone) {
        commit();
    }
    Gui::Command::updateActive();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    return true;
}

bool TaskLineDecor::reject()
{
    clearHover();
    stopListening();
    if (m_doc && !m_gone) {
        for (auto& lines : m_views) {
            putBack(lines);
        }
    }
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    return false;
}

void TaskLineDecor::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}
//////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskRestoreLines::TaskRestoreLines(TechDraw::DrawViewPart* partFeat,
                                   TaskLineDecor* parent) :
    ui(new Ui_TaskRestoreLines),
    m_partFeat(partFeat),
    m_parent(parent)
{
    ui->setupUi(this);

    connect(ui->pb_All, &QPushButton::clicked, this, &TaskRestoreLines::onAllPressed);
    connect(ui->pb_Geometry, &QPushButton::clicked, this, &TaskRestoreLines::onGeometryPressed);
    connect(ui->pb_Cosmetic, &QPushButton::clicked, this, &TaskRestoreLines::onCosmeticPressed);
    connect(ui->pb_Center, &QPushButton::clicked, this, &TaskRestoreLines::onCenterPressed);

    initUi();
}

TaskRestoreLines::~TaskRestoreLines()
{
}

void TaskRestoreLines::setView(TechDraw::DrawViewPart* partFeat)
{
    m_partFeat = partFeat;
    if (m_partFeat) {
        initUi();
    }
    setEnabled(m_partFeat != nullptr);
}

void TaskRestoreLines::initUi()
{
    ui->l_All->setText(QString::number(countInvisibleLines()));
    ui->l_Geometry->setText(QString::number(countInvisibleGeoms()));
    ui->l_Cosmetic->setText(QString::number(countInvisibleCosmetics()));
    ui->l_Center->setText(QString::number(countInvisibleCenters()));
}

void TaskRestoreLines::onAllPressed()
{
    // its step holds the drawing as it is, without the preview
    m_parent->suspendPreview();
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Restore invisible lines"));
    restoreInvisibleLines();
    Gui::Command::commitCommand();
    initUi();
    m_parent->resumePreview();
}

void TaskRestoreLines::onGeometryPressed()
{
    // its step holds the drawing as it is, without the preview
    m_parent->suspendPreview();
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Restore invisible lines"));
    restoreInvisibleGeoms();
    Gui::Command::commitCommand();
    initUi();
    m_parent->resumePreview();
}

void TaskRestoreLines::onCosmeticPressed()
{
    // its step holds the drawing as it is, without the preview
    m_parent->suspendPreview();
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Restore invisible lines"));
    restoreInvisibleCosmetics();
    Gui::Command::commitCommand();
    initUi();
    m_parent->resumePreview();
}

void TaskRestoreLines::onCenterPressed()
{
    // its step holds the drawing as it is, without the preview
    m_parent->suspendPreview();
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Restore invisible lines"));
    restoreInvisibleCenters();
    Gui::Command::commitCommand();
    initUi();
    m_parent->resumePreview();
}

int TaskRestoreLines::countInvisibleLines()
{
    int result = 0;
    result += countInvisibleGeoms();
    result += countInvisibleCosmetics();
    result += countInvisibleCenters();
    return result;
}

int TaskRestoreLines::countInvisibleGeoms()
{
    int iGeoms = 0;
    const std::vector<TechDraw::GeomFormat*> geoms = m_partFeat->GeomFormats.getValues();
    for (auto& g : geoms) {
        if (!g->m_format.m_visible) {
            iGeoms++;
        }
    }
    return iGeoms;
}

int TaskRestoreLines::countInvisibleCosmetics()
{
    int iCosmos = 0;
    const std::vector<TechDraw::CosmeticEdge*> cosmos = m_partFeat->CosmeticEdges.getValues();
    for (auto& c : cosmos) {
        if (!c->m_format.m_visible) {
            iCosmos++;
        }
    }
    return iCosmos++;
}

int TaskRestoreLines::countInvisibleCenters()
{
    int iCenter = 0;
    const std::vector<TechDraw::CenterLine*> centers = m_partFeat->CenterLines.getValues();
    for (auto& c : centers) {
        if (!c->m_format.m_visible) {
            iCenter++;
        }
    }
    return iCenter++;
}

void TaskRestoreLines::restoreInvisibleLines()
{
    restoreInvisibleGeoms();
    restoreInvisibleCosmetics();
    restoreInvisibleCenters();
}

// The lines are shown on copies and the list set with them: a line changed where it stands
// is already changed in the copy the undo step takes of the list as it is set.
void TaskRestoreLines::restoreInvisibleGeoms()
{
    std::vector<TechDraw::GeomFormat*> geoms = m_partFeat->GeomFormats.getValues();
    std::vector<TechDraw::GeomFormat*> shown;
    for (auto& g : geoms) {
        if (!g->m_format.m_visible) {
            g = g->clone();
            g->m_format.m_visible = true;
            shown.push_back(g);
        }
    }
    if (shown.empty()) {
        return;
    }
    // the list keeps copies of its own and frees the ones it had
    m_partFeat->GeomFormats.setValues(geoms);
    for (auto g : shown) {
        delete g;
    }
    m_parent->apply(false);                   //don't undo the work we just did
}

void TaskRestoreLines::restoreInvisibleCosmetics()
{
    std::vector<TechDraw::CosmeticEdge*> cosmos = m_partFeat->CosmeticEdges.getValues();
    std::vector<TechDraw::CosmeticEdge*> replaced;
    for (auto& c : cosmos) {
        if (!c->m_format.m_visible) {
            replaced.push_back(c);
            c = c->clone();
            c->m_format.m_visible = true;
        }
    }
    if (replaced.empty()) {
        return;
    }
    // the list takes the copies as they are; the lines they replace are freed here
    m_partFeat->CosmeticEdges.setValues(cosmos);
    for (auto c : replaced) {
        delete c;
    }
    m_parent->apply(false);                   //don't undo the work we just did
}

void TaskRestoreLines::restoreInvisibleCenters()
{
    std::vector<TechDraw::CenterLine*> centers = m_partFeat->CenterLines.getValues();
    std::vector<TechDraw::CenterLine*> replaced;
    for (auto& c : centers) {
        if (!c->m_format.m_visible) {
            replaced.push_back(c);
            c = c->clone();
            c->m_format.m_visible = true;
        }
    }
    if (replaced.empty()) {
        return;
    }
    m_partFeat->CenterLines.setValues(centers);
    for (auto c : replaced) {
        delete c;
    }
    m_parent->apply(false);                   //don't undo the work we just did
}


bool TaskRestoreLines::accept()
{
//    Base::Console().Message("TRL::accept()\n");
    return true;
}

bool TaskRestoreLines::reject()
{
//    Base::Console().Message("TRL::reject()\n");
    return false;
}

void TaskRestoreLines::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgLineDecor::TaskDlgLineDecor(TechDraw::DrawViewPart* partFeat,
                                   std::vector<std::string> edgeNames) :
    TaskDialog()
{
    build({{partFeat, edgeNames}});
}

TaskDlgLineDecor::TaskDlgLineDecor(
    const std::vector<std::pair<TechDraw::DrawViewPart*, std::vector<std::string>>>& views) :
    TaskDialog()
{
    build(views);
}

void TaskDlgLineDecor::build(
    const std::vector<std::pair<TechDraw::DrawViewPart*, std::vector<std::string>>>& views)
{
    widget  = new TaskLineDecor(views);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_DecorateLine"),
                                         widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);

    restore = new TaskRestoreLines(widget->currentView(), widget);
    restoreBox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_DecorateLine"),
                                         tr("Restore Invisible Lines"), true, nullptr);
    restoreBox->groupLayout()->addWidget(restore);
    Content.push_back(restoreBox);

    // the Restore buttons act on the view the list is on
    QPointer<TaskRestoreLines> restoring(restore);
    QPointer<TaskLineDecor> lines(widget);
    QObject::connect(widget, &TaskLineDecor::currentViewChanged, restore, [restoring, lines]() {
        if (restoring && lines) {
            restoring->setView(lines->currentView());
        }
    });
    // its view gone while it is open (an undo of its making): it closes
    QObject::connect(widget, &TaskLineDecor::lostItsView, widget, [this]() {
        if (restore) {
            restore->setView(nullptr);
        }
        QPointer<TaskDialog> self(this);
        QTimer::singleShot(0, [self]() {
            if (self && Gui::Control().activeDialog() == self) {
                Gui::Control().reject();
            }
        });
    });
}

TaskDlgLineDecor::~TaskDlgLineDecor()
{
}

//==== calls from the TaskView ===============================================================
void TaskDlgLineDecor::open()
{

}

void TaskDlgLineDecor::clicked(int i)
{
    Q_UNUSED(i);
}

void TaskDlgLineDecor::closed()
{
    if (widget) {
        widget->dropped();
    }
}

bool TaskDlgLineDecor::accept()
{
//    Base::Console().Message("TDLD::accept()\n");
    widget->accept();
    return true;
}

bool TaskDlgLineDecor::reject()
{
//    Base::Console().Message("TDLD::reject()\n");
    widget->reject();
    return true;
}

#include <Mod/TechDraw/Gui/moc_TaskLineDecor.cpp>
