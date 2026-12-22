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
# include <QApplication>
# include <QButtonGroup>
# include <QColorDialog>
# include <QComboBox>
# include <QDoubleSpinBox>
# include <QGraphicsPathItem>
# include <QGraphicsScene>
# include <QHBoxLayout>
# include <QImage>
# include <QLabel>
# include <QMouseEvent>
# include <QPainter>
# include <QPushButton>
# include <QStyledItemDelegate>
# include <QTimer>
# include <QToolButton>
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

// the roles a row carries
constexpr int IndexRole = Qt::UserRole;          //!< the edge number, on the Line cell
constexpr int ValueRole = Qt::UserRole + 1;      //!< what a cell's own painting draws
constexpr int ShownRole = Qt::UserRole + 2;      //!< whether the page draws the line
constexpr int TagRole = Qt::UserRole + 3;        //!< the Line cell's grey tag
constexpr int KindRole = Qt::UserRole + 4;       //!< 0 visible, 1 hidden, 2 cosmetic, 3 centre

// the fixed widths of the columns that draw rather than say
constexpr int EyeWidth = 24;
constexpr int StyleWidth = 56;
constexpr int ColorWidth = 38;

QIcon eyeIcon(bool shown)
{
    return QIcon(Gui::BitmapFactory().pixmap(shown ? "TreeItemVisible" : "TreeItemInvisible"));
}
}   // namespace


namespace TechDrawGui
{
//! What a cell draws -- the eye, the line's name and its grey tag, a sample
//! of its style, its colour -- and the editor a click on it opens: the style
//! a dropdown of samples, the weight a spin box. A value chosen goes to
//! every row the edit is for, through the dialog.
class LineListDelegate : public QStyledItemDelegate
{
public:
    LineListDelegate(TaskLineDecor* owner, QObject* parent)
        : QStyledItemDelegate(parent), m_owner(owner)
    {}

    void paint(QPainter* painter, const QStyleOptionViewItem& option,
               const QModelIndex& index) const override;
    QWidget* createEditor(QWidget* parent, const QStyleOptionViewItem& option,
                          const QModelIndex& index) const override;
    void setEditorData(QWidget* editor, const QModelIndex& index) const override;
    void setModelData(QWidget* editor, QAbstractItemModel* model,
                      const QModelIndex& index) const override;
    void updateEditorGeometry(QWidget* editor, const QStyleOptionViewItem& option,
                              const QModelIndex& index) const override;

    //! the rows the editor open now applies to, taken when it opened
    std::vector<int> rows;

private:
    TaskLineDecor* m_owner;
};
}   // namespace TechDrawGui

/// What a cell's text and lines are drawn in here. On a selected row the
/// palette's colour for it, unless that cannot be seen on what the style paints
/// under the row: it is meant for a selection in the highlight colour, and
/// Windows 11's style tints the row a little instead, white on nearly white, as
/// macOS greys the row of a list out of the focus (register 863). Which one it
/// is, is asked of the style, by letting it paint.
static QColor inkOf(const QStyleOptionViewItem& option)
{
    QPalette::ColorGroup group = QPalette::Disabled;
    if (option.state & QStyle::State_Enabled) {
        group = option.state & QStyle::State_Active ? QPalette::Normal : QPalette::Inactive;
    }
    const QColor text = option.palette.color(group, QPalette::Text);
    if (!(option.state & QStyle::State_Selected)) {
        return text;
    }
    const QColor chosen = option.palette.color(group, QPalette::HighlightedText);
    constexpr int side = 24;
    QImage under(side, side, QImage::Format_ARGB32_Premultiplied);
    under.fill(option.palette.color(group, QPalette::Base));
    QStyleOptionViewItem row(option);
    row.rect = under.rect();
    row.text.clear();
    row.icon = QIcon();
    row.features = QStyleOptionViewItem::None;
    row.state &= ~QStyle::State_HasFocus;
    row.viewItemPosition = QStyleOptionViewItem::Middle;
    {
        QPainter painter(&under);
        const QStyle* style = option.widget ? option.widget->style() : QApplication::style();
        style->drawControl(QStyle::CE_ItemViewItem, &row, &painter, option.widget);
    }
    const QColor ground = under.pixelColor(side / 2, side / 2);
    // WCAG's contrast, 1 to 21
    auto light = [](const QColor& c) {
        auto part = [](double v) {
            return v <= 0.03928 ? v / 12.92 : std::pow((v + 0.055) / 1.055, 2.4);
        };
        return 0.2126 * part(c.redF()) + 0.7152 * part(c.greenF()) + 0.0722 * part(c.blueF());
    };
    auto contrast = [&](const QColor& c) {
        const double a = light(c);
        const double b = light(ground);
        return (std::max(a, b) + 0.05) / (std::min(a, b) + 0.05);
    };
    constexpr double seen = 3.0;
    return contrast(chosen) >= seen || contrast(chosen) >= contrast(text) ? chosen : text;
}

void LineListDelegate::paint(QPainter* painter, const QStyleOptionViewItem& option,
                             const QModelIndex& index) const
{
    QStyleOptionViewItem opt(option);
    initStyleOption(&opt, index);
    const bool shown = index.sibling(index.row(), TaskLineDecor::ColShown)
                           .data(ShownRole).toBool();
    const int column = index.column();
    if (column == TaskLineDecor::ColLine || column == TaskLineDecor::ColWeight) {
        if (!shown) {
            opt.palette.setColor(QPalette::Text, opt.palette.color(QPalette::Disabled,
                                                                    QPalette::Text));
        }
        if (column == TaskLineDecor::ColWeight || index.data(TagRole).toString().isEmpty()) {
            QStyledItemDelegate::paint(painter, opt, index);
            return;
        }
        // the name, then the tag in grey after it
        const QString tag = index.data(TagRole).toString();
        opt.text.clear();
        const QWidget* widget = opt.widget;
        QStyle* style = widget ? widget->style() : QApplication::style();
        style->drawControl(QStyle::CE_ItemViewItem, &opt, painter, widget);
        QRect r = style->subElementRect(QStyle::SE_ItemViewItemText, &opt, widget);
        painter->save();
        painter->setFont(opt.font);
        const bool selected = opt.state & QStyle::State_Selected;
        const QColor ink = inkOf(opt);
        painter->setPen(ink);
        const QString name = index.data(Qt::DisplayRole).toString();
        painter->drawText(r, Qt::AlignVCenter | Qt::AlignLeft, name);
        QFont plain(opt.font);
        plain.setBold(false);
        const int nameWidth = QFontMetrics(opt.font).horizontalAdvance(name);
        r.setLeft(r.left() + nameWidth);
        QColor grey = selected ? ink : opt.palette.color(QPalette::Disabled, QPalette::Text);
        if (selected) {
            grey.setAlphaF(0.7);
        }
        painter->setFont(plain);
        painter->setPen(grey);
        painter->drawText(r, Qt::AlignVCenter | Qt::AlignLeft,
                          QStringLiteral(" \u00b7 ") + tag);
        painter->restore();
        return;
    }
    // the drawn cells: the item's background and selection, no text
    opt.text.clear();
    opt.icon = QIcon();
    const QWidget* widget = opt.widget;
    QStyle* style = widget ? widget->style() : QApplication::style();
    style->drawControl(QStyle::CE_ItemViewItem, &opt, painter, widget);
    const QRect r = opt.rect;
    painter->save();
    if (!shown) {
        painter->setOpacity(0.4);
    }
    if (column == TaskLineDecor::ColShown) {
        const int side = qMin(16, r.height() - 2);
        const QRect box(r.x() + (r.width() - side) / 2, r.y() + (r.height() - side) / 2, side, side);
        eyeIcon(index.data(ValueRole).toBool()).paint(painter, box);
    }
    else if (column == TaskLineDecor::ColStyle) {
        QPen pen = m_owner->m_lineGenerator->getLinePen(index.data(ValueRole).toInt(), 1.0);
        pen.setDashOffset(0.0);
        pen.setCapStyle(Qt::FlatCap);
        pen.setWidthF(1.0);
        pen.setColor(inkOf(opt));
        painter->setRenderHint(QPainter::Antialiasing, false);
        painter->setPen(pen);
        // two strokes one above the other: a sample that reads at the size
        // of a row, the dashes not stretched
        const int y = r.center().y();
        painter->drawLine(r.left() + 6, y, r.right() - 6, y);
        painter->drawLine(r.left() + 6, y + 1, r.right() - 6, y + 1);
    }
    else if (column == TaskLineDecor::ColColor) {
        const QColor color = index.data(ValueRole).value<QColor>();
        const QRect swatch(r.x() + (r.width() - 24) / 2, r.y() + (r.height() - 12) / 2, 24, 12);
        painter->fillRect(swatch, color);
        // framed in the text's colour: a black swatch reads on a dark list
        QColor frame = opt.palette.color(QPalette::Text);
        frame.setAlphaF(0.6);
        painter->setPen(frame);
        painter->drawRect(swatch.adjusted(0, 0, -1, -1));
    }
    painter->restore();
}

QWidget* LineListDelegate::createEditor(QWidget* parent, const QStyleOptionViewItem& option,
                                        const QModelIndex& index) const
{
    Q_UNUSED(option);
    if (index.column() == TaskLineDecor::ColStyle) {
        auto combo = new QComboBox(parent);
        combo->setObjectName(QStringLiteral("cb_Style"));
        DrawGuiUtil::loadLineStyleChoices(combo, m_owner->m_lineGenerator);
        // the style is chosen by choosing it: no Enter, no leaving the cell
        QObject::connect(combo, qOverload<int>(&QComboBox::activated), combo,
                         [this, combo](int) {
                             auto self = const_cast<LineListDelegate*>(this);   // NOLINT
                             Q_EMIT self->commitData(combo);
                             Q_EMIT self->closeEditor(combo);
                         });
        return combo;
    }
    if (index.column() == TaskLineDecor::ColWeight) {
        auto spin = new QDoubleSpinBox(parent);
        spin->setObjectName(QStringLiteral("dsb_Weight"));
        spin->setDecimals(2);
        spin->setRange(0.0, 100.0);
        spin->setSingleStep(0.05);
        spin->setSuffix(QStringLiteral(" mm"));
        // each step shown on the page as it is taken
        QObject::connect(spin, qOverload<double>(&QDoubleSpinBox::valueChanged), spin,
                         [this](double value) {
                             if (!rows.empty()) {
                                 m_owner->setField(rows, TaskLineDecor::Field::Weight, value);
                             }
                         });
        return spin;
    }
    return nullptr;
}

void LineListDelegate::setEditorData(QWidget* editor, const QModelIndex& index) const
{
    if (auto combo = qobject_cast<QComboBox*>(editor)) {
        QSignalBlocker block(combo);
        combo->setCurrentIndex(index.data(ValueRole).toInt() - 1);
        QTimer::singleShot(0, combo, [combo]() { combo->showPopup(); });
    }
    else if (auto spin = qobject_cast<QDoubleSpinBox*>(editor)) {
        // The box's own value, put on the page as it was taken and written
        // back into its row, comes back here while it is still being typed:
        // set again, it rewrote the text under the keys, "1" as "1.00 mm",
        // and ".4" could not follow (register 670). What the box holds
        // already, to the places it shows, is left as the user has it.
        const double value = index.data(ValueRole).toDouble();
        const double half = 0.5 * std::pow(10.0, -spin->decimals());
        if (std::abs(spin->value() - value) < half) {
            return;
        }
        QSignalBlocker block(spin);
        spin->setValue(value);
    }
}

void LineListDelegate::setModelData(QWidget* editor, QAbstractItemModel* model,
                                    const QModelIndex& index) const
{
    Q_UNUSED(model);
    Q_UNUSED(index);
    if (rows.empty()) {
        return;
    }
    if (auto combo = qobject_cast<QComboBox*>(editor)) {
        if (combo->currentIndex() >= 0) {
            m_owner->setField(rows, TaskLineDecor::Field::Style, combo->currentIndex() + 1);
        }
    }
    else if (auto spin = qobject_cast<QDoubleSpinBox*>(editor)) {
        m_owner->setField(rows, TaskLineDecor::Field::Weight, spin->value());
    }
}

void LineListDelegate::updateEditorGeometry(QWidget* editor, const QStyleOptionViewItem& option,
                                            const QModelIndex& index) const
{
    Q_UNUSED(index);
    // as wide as its contents need, the cell narrower than that
    QRect r = option.rect;
    r.setWidth(qMax(r.width(), editor->sizeHint().width()));
    if (auto view = qobject_cast<QAbstractItemView*>(parent())) {
        const int right = view->viewport()->width();
        if (r.right() > right) {
            r.moveRight(right);
        }
    }
    editor->setGeometry(r);
}

//////////////////////////////////////////////////////////////////////////////

LineListHeader::LineListHeader(QWidget* parent) : QHeaderView(Qt::Horizontal, parent)
{
    setSectionsClickable(true);
    setMouseTracking(true);
}

void LineListHeader::paintSection(QPainter* painter, const QRect& rect, int logicalIndex) const
{
    painter->save();
    QHeaderView::paintSection(painter, rect, logicalIndex);
    painter->restore();
    if (logicalIndex != TaskLineDecor::ColShown) {
        return;
    }
    const int side = qMin(16, rect.height() - 4);
    const QRect box(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2,
                    side, side);
    eyeIcon(true).paint(painter, box);
}

void LineListHeader::mousePressEvent(QMouseEvent* event)
{
    if (event->button() == Qt::LeftButton
        && logicalIndexAt(event->position().toPoint()) == TaskLineDecor::ColShown) {
        Q_EMIT eyeClicked();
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
    ui(new Ui_TaskLineDecor)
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
            if (key.kind < 0) {
                continue;
            }
            bool have = false;
            for (auto& k : lines.selected) {
                have = have || sameLine(view, k, key);
            }
            if (!have) {
                lines.selected.push_back(key);
            }
        }
    }

    initUi();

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
    // the filter, and Show all, above the list
    auto bar = new QHBoxLayout();
    bar->setSpacing(0);
    m_filters = new QButtonGroup(this);
    m_filters->setExclusive(true);
    const std::pair<Filter, QString> filters[] = {
        {FilterAll, tr("All")},
        {FilterHidden, tr("Hidden")},
        {FilterCosmetic, tr("Cosmetic")},
        {FilterChanged, tr("Changed")},
    };
    const char* names[] = {"tb_FilterAll", "tb_FilterHidden", "tb_FilterCosmetic",
                           "tb_FilterChanged"};
    for (auto& [filter, text] : filters) {
        auto button = new QToolButton(this);
        button->setObjectName(QString::fromLatin1(names[filter]));
        button->setText(text);
        button->setCheckable(true);
        button->setAutoRaise(true);
        button->setChecked(filter == FilterAll);
        m_filters->addButton(button, filter);
        bar->addWidget(button);
    }
    m_filters->button(FilterHidden)->setToolTip(tr("Only the hidden edges"));
    m_filters->button(FilterCosmetic)->setToolTip(tr("Only the cosmetic and center lines"));
    m_filters->button(FilterChanged)->setToolTip(tr("Only the lines changed here"));
    bar->addStretch(1);
    m_showAll = new QPushButton(tr("Show all"), this);
    m_showAll->setObjectName(QStringLiteral("pb_ShowAll"));
    m_showAll->setToolTip(tr("Shows every line of the view that is hidden"));
    bar->addWidget(m_showAll);
    ui->verticalLayout->addLayout(bar);

    // the list of the view's lines, the panel's whole width and the height
    // left over
    m_list = new QTreeWidget(this);
    m_list->setObjectName(QStringLiteral("tw_Lines"));
    m_header = new LineListHeader(m_list);
    m_header->setObjectName(QStringLiteral("hv_Lines"));
    m_list->setHeader(m_header);
    m_delegate = new LineListDelegate(this, m_list);
    m_list->setItemDelegate(m_delegate);
    m_list->setRootIsDecorated(false);
    m_list->setUniformRowHeights(true);
    m_list->setAllColumnsShowFocus(true);
    m_list->setSelectionMode(QAbstractItemView::ExtendedSelection);
    m_list->setEditTriggers(QAbstractItemView::NoEditTriggers);
    m_list->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    m_list->setMouseTracking(true);
    m_list->viewport()->installEventFilter(this);
    m_list->setColumnCount(ColCount);
    m_list->setHeaderLabels({QString(), tr("Line"), tr("Style"), tr("Weight (mm)"), tr("Color")});
    m_list->headerItem()->setToolTip(ColShown,
                                     tr("Shows or hides the selected lines, or every line "
                                        "listed when none is selected"));
    m_header->setStretchLastSection(false);
    m_header->setMinimumSectionSize(EyeWidth);
    m_header->setSectionResizeMode(ColShown, QHeaderView::Fixed);
    m_header->setSectionResizeMode(ColLine, QHeaderView::Stretch);
    m_header->setSectionResizeMode(ColStyle, QHeaderView::Fixed);
    m_header->setSectionResizeMode(ColWeight, QHeaderView::ResizeToContents);
    m_header->setSectionResizeMode(ColColor, QHeaderView::Fixed);
    m_header->resizeSection(ColShown, EyeWidth);
    m_header->resizeSection(ColStyle, StyleWidth);
    m_header->resizeSection(ColColor, ColorWidth);
    m_list->setMinimumHeight(160);
    m_list->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
    ui->verticalLayout->addWidget(m_list, 1);

    m_notice = new QLabel(this);
    m_notice->setObjectName(QStringLiteral("l_LinesNotice"));
    m_notice->setWordWrap(true);
    m_notice->hide();
    ui->verticalLayout->addWidget(m_notice);

    m_hint = new QLabel(tr("Click a cell to change it; select several rows to change them "
                           "together."),
                        this);
    m_hint->setObjectName(QStringLiteral("l_LinesHint"));
    m_hint->setWordWrap(true);
    QFont small = m_hint->font();
    small.setPointSizeF(small.pointSizeF() * 0.9);
    m_hint->setFont(small);
    ui->verticalLayout->addWidget(m_hint);

    connect(m_filters, &QButtonGroup::idClicked, this, &TaskLineDecor::onFilter);
    connect(m_showAll, &QPushButton::clicked, this, &TaskLineDecor::onShowAll);
    connect(m_header, &LineListHeader::eyeClicked, this, &TaskLineDecor::onHeaderEye);
    connect(m_header, &LineListHeader::hovered, this, &TaskLineDecor::onHeaderHovered);
    connect(m_list, &QTreeWidget::itemSelectionChanged, this, &TaskLineDecor::onListSelection);
}

QString TaskLineDecor::title() const
{
    TechDraw::DrawViewPart* view = currentView();
    return view ? tr("Lines of %1").arg(QString::fromStdString(view->Label.getStrValue()))
                : windowTitle();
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

bool TaskLineDecor::sameLine(TechDraw::DrawViewPart* view, const LineKey& a,
                             const LineKey& b) const
{
    if (a == b) {
        return true;
    }
    const int index = indexOf(view, a);
    return index >= 0 && index == indexOf(view, b);
}

void TaskLineDecor::fillList()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    m_filling = true;
    m_list->clear();
    if (view) {
        const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
        QList<QTreeWidgetItem*> items;
        for (int i = 0; i < int(edges.size()); i++) {
            if (!edges.at(i)) {
                continue;
            }
            auto item = new QTreeWidgetItem();
            item->setFlags(Qt::ItemIsEnabled | Qt::ItemIsSelectable | Qt::ItemIsEditable);
            item->setData(ColLine, IndexRole, i);
            item->setText(ColLine, QString::fromStdString(DrawUtil::makeGeomName("Edge", i)));
            items.append(item);
        }
        m_list->addTopLevelItems(items);
        // the rows selected when the list was last on this view
        std::set<int> selected;
        for (auto& k : lines->selected) {
            selected.insert(indexOf(view, k));
        }
        QTreeWidgetItem* last = nullptr;
        for (auto item : items) {
            if (selected.count(item->data(ColLine, IndexRole).toInt())) {
                item->setSelected(true);
                last = item;
            }
        }
        if (last) {
            m_list->scrollToItem(last);
        }
    }
    m_filling = false;
    refreshRows();
}

int TaskLineDecor::drawnStyle(TechDraw::DrawViewPart* view, int index) const
{
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    BaseGeomPtr geom = index >= 0 && index < int(edges.size()) ? edges.at(index) : nullptr;
    // a hidden edge takes the hidden line style whatever its format says
    // (QGIViewPart::drawViewPart)
    if (geom && !geom->getCosmetic() && !geom->getHlrVisible()) {
        return Preferences::HiddenLineStyle();
    }
    return lookOf(view, index).getLineNumber();
}

void TaskLineDecor::refreshRows()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    const TechDraw::BaseGeomPtrVector edges = view->getEdgeGeometry();
    const auto descriptions = m_lineGenerator->getLoadedDescriptions();
    m_filling = true;
    int widest = 0;
    QFont bold = m_list->font();
    bold.setBold(true);
    const QFontMetrics metrics(bold);
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        const int i = item->data(ColLine, IndexRole).toInt();
        if (i < 0 || i >= int(edges.size()) || !edges.at(i)) {
            continue;
        }
        BaseGeomPtr geom = edges.at(i);
        QString tag;
        int kind = 0;
        bool classDrawn = true;
        if (geom->getCosmetic()) {
            const bool centre = geom->source() == SourceType::CENTERLINE;
            tag = centre ? tr("center line") : tr("cosmetic");
            kind = centre ? 3 : 2;
        }
        else if (!geom->getHlrVisible()) {
            tag = tr("hidden");
            kind = 1;
            classDrawn = classShown(view, geom);
        }
        else {
            classDrawn = classShown(view, geom);
        }
        const LineFormat lf = lookOf(view, i);
        const bool shown = classDrawn && lf.m_visible;
        item->setData(ColShown, ValueRole, lf.m_visible);
        item->setData(ColShown, ShownRole, shown);
        item->setData(ColShown, KindRole, kind);
        item->setToolTip(ColShown, !classDrawn
                             ? tr("The view does not draw lines of this kind (its own "
                                  "settings)")
                             : lf.m_visible ? tr("Shown: click to hide")
                                            : tr("Hidden: click to show"));
        item->setData(ColLine, TagRole, tag);
        QFont font = m_list->font();
        const bool isChanged = changed(view, *lines, i);
        font.setBold(isChanged);
        item->setFont(ColLine, font);
        item->setData(ColLine, Qt::AccessibleDescriptionRole,
                      isChanged ? QStringLiteral("changed") : QString());
        widest = std::max(widest, metrics.horizontalAdvance(
                                      item->text(ColLine)
                                      + (tag.isEmpty() ? QString()
                                                       : QStringLiteral(" \u00b7 ") + tag)));
        const int number = drawnStyle(view, i);
        item->setData(ColStyle, ValueRole, number);
        const QString styleName = number >= 1 && number <= int(descriptions.size())
            ? QString::fromStdString(descriptions.at(number - 1))
            : QString::number(number);
        // the name for a reader and the tip; the cell draws the sample
        item->setText(ColStyle, styleName);
        item->setToolTip(ColStyle, styleName);
        item->setData(ColWeight, ValueRole, lf.m_weight);
        item->setText(ColWeight, QString::number(lf.m_weight, 'f', 2));
        item->setTextAlignment(ColWeight, Qt::AlignRight | Qt::AlignVCenter);
        const QColor color = lf.m_color.asValue<QColor>();
        item->setData(ColColor, ValueRole, color);
        item->setText(ColColor, color.name());
        item->setToolTip(ColColor, color.name());
    }
    m_filling = false;
    // the narrowest the list goes: every column whole, the longest name and
    // tag in the Line column
    const int margins = 2 * m_list->frameWidth()
        + m_list->style()->pixelMetric(QStyle::PM_ScrollBarExtent, nullptr, m_list) + 4;
    const int lineColumn = std::max(widest + 3 * m_list->style()->pixelMetric(
                                        QStyle::PM_FocusFrameHMargin, nullptr, m_list) + 8,
                                    m_header->sectionSizeHint(ColLine));
    const int weightColumn = m_header->sectionSizeHint(ColWeight);
    m_list->setMinimumWidth(EyeWidth + lineColumn + StyleWidth + weightColumn + ColorWidth
                            + margins);
    applyFilter();
}

void TaskLineDecor::applyFilter()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        const int kind = item->data(ColShown, KindRole).toInt();
        bool pass = true;
        switch (m_filter) {
            case FilterHidden:
                pass = kind == 1;
                break;
            case FilterCosmetic:
                pass = kind == 2 || kind == 3;
                break;
            case FilterChanged:
                pass = view && changed(view, *lines, item->data(ColLine, IndexRole).toInt());
                break;
            default:
                break;
        }
        item->setHidden(!pass);
        // a row the filter hides is not edited behind the user's back
        if (!pass && item->isSelected()) {
            item->setSelected(false);
        }
    }
}

void TaskLineDecor::onFilter(int filter)
{
    m_filter = filter;
    clearHover();
    applyFilter();
}

void TaskLineDecor::onListSelection()
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (m_filling || !view) {
        return;
    }
    lines->selected.clear();
    for (QTreeWidgetItem* item : m_list->selectedItems()) {
        LineKey key = keyOf(view, item->data(ColLine, IndexRole).toInt());
        if (key.kind >= 0) {
            lines->selected.push_back(key);
        }
    }
}

std::vector<int> TaskLineDecor::selectedIndexes() const
{
    std::vector<int> indexes;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        if (item->isSelected() && !item->isHidden()) {
            indexes.push_back(item->data(ColLine, IndexRole).toInt());
        }
    }
    return indexes;
}

std::vector<int> TaskLineDecor::rowsFor(QTreeWidgetItem* item) const
{
    if (item && item->isSelected()) {
        return selectedIndexes();
    }
    if (item) {
        return {item->data(ColLine, IndexRole).toInt()};
    }
    return {};
}

void TaskLineDecor::onHeaderEye()
{
    std::vector<int> indexes = selectedIndexes();
    if (indexes.empty()) {
        for (int row = 0; row < m_list->topLevelItemCount(); row++) {
            QTreeWidgetItem* item = m_list->topLevelItem(row);
            if (!item->isHidden()) {
                indexes.push_back(item->data(ColLine, IndexRole).toInt());
            }
        }
    }
    // all of them shown: they hide; else they all show
    bool allShown = true;
    TechDraw::DrawViewPart* view = currentView();
    if (!view || indexes.empty()) {
        return;
    }
    for (int i : indexes) {
        allShown = allShown && lookOf(view, i).m_visible;
    }
    setField(indexes, Field::Visible, !allShown);
}

void TaskLineDecor::onShowAll()
{
    TechDraw::DrawViewPart* view = currentView();
    if (!view) {
        return;
    }
    std::vector<int> hidden;
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        const int i = m_list->topLevelItem(row)->data(ColLine, IndexRole).toInt();
        if (!lookOf(view, i).m_visible) {
            hidden.push_back(i);
        }
    }
    if (!hidden.empty()) {
        setField(hidden, Field::Visible, true);
    }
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
    showHover(selectedIndexes());
}

void TaskLineDecor::toggleShown(QTreeWidgetItem* item)
{
    const bool visible = item->data(ColShown, ValueRole).toBool();
    setField(rowsFor(item), Field::Visible, !visible);
}

void TaskLineDecor::chooseColor(QTreeWidgetItem* item)
{
    const std::vector<int> rows = rowsFor(item);
    if (rows.empty()) {
        return;
    }
    auto dialog = new QColorDialog(item->data(ColColor, ValueRole).value<QColor>(), this);
    dialog->setObjectName(QStringLiteral("cd_LineColor"));
    dialog->setAttribute(Qt::WA_DeleteOnClose);
    dialog->setOption(QColorDialog::DontUseNativeDialog);
    dialog->setWindowTitle(tr("Line color"));
    connect(dialog, &QColorDialog::colorSelected, this, [this, rows](const QColor& color) {
        if (color.isValid()) {
            setField(rows, Field::Color, color);
        }
    });
    dialog->open();
}

bool TaskLineDecor::eventFilter(QObject* watched, QEvent* event)
{
    if (m_list && watched == m_list->viewport()) {
        if (event->type() == QEvent::MouseButtonPress
            || event->type() == QEvent::MouseButtonDblClick) {
            auto me = static_cast<QMouseEvent*>(event);
            const QPoint pos = me->position().toPoint();
            QTreeWidgetItem* item = m_list->itemAt(pos);
            const int column = m_list->columnAt(pos.x());
            const bool plain = !(me->modifiers() & (Qt::ControlModifier | Qt::ShiftModifier
                                                    | Qt::MetaModifier));
            if (item && me->button() == Qt::LeftButton && plain && column != ColLine
                && column >= 0) {
                // a click on a cell edits it: on every selected row when this
                // row is one of them, else on this row, which it selects
                if (!item->isSelected()) {
                    m_list->setCurrentItem(item, column,
                                           QItemSelectionModel::ClearAndSelect
                                               | QItemSelectionModel::Rows);
                }
                if (event->type() == QEvent::MouseButtonDblClick) {
                    return true;
                }
                if (column == ColShown) {
                    toggleShown(item);
                }
                else if (column == ColColor) {
                    chooseColor(item);
                }
                else {
                    m_delegate->rows = rowsFor(item);
                    m_list->editItem(item, column);
                }
                return true;
            }
        }
        if (event->type() == QEvent::MouseMove || event->type() == QEvent::HoverMove) {
            QPoint pos = event->type() == QEvent::MouseMove
                ? static_cast<QMouseEvent*>(event)->position().toPoint()
                : static_cast<QHoverEvent*>(event)->position().toPoint();
            QTreeWidgetItem* item = m_list->itemAt(pos);
            const int index = item ? item->data(ColLine, IndexRole).toInt() : -1;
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
        selectByName(subName);
    }
    // the pick is the dialog's: the selection is left as it was
    Gui::Selection().rmvSelection(doc.c_str(), name.c_str(), subName.c_str());
}

void TaskLineDecor::selectByName(const std::string& subName)
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view) {
        return;
    }
    const int index = DrawUtil::getIndexFromName(subName);
    if (keyOf(view, index).kind < 0) {
        return;
    }
    // a pick on the page adds its row to the selection, never takes one out
    for (int row = 0; row < m_list->topLevelItemCount(); row++) {
        QTreeWidgetItem* item = m_list->topLevelItem(row);
        if (item->data(ColLine, IndexRole).toInt() == index) {
            if (item->isHidden()) {
                // the filter let it out: the list shows every line again
                m_filter = FilterAll;
                m_filters->button(FilterAll)->setChecked(true);
                applyFilter();
            }
            m_list->setCurrentItem(item, ColLine,
                                   QItemSelectionModel::Select | QItemSelectionModel::Rows);
            m_list->scrollToItem(item);
            break;
        }
    }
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
    // the selected and the changed lines found again on the drawing as it
    // is now, each keyed afresh; one not found is dropped, never taken for
    // another
    auto again = [&](const LineKey& k, LineKey& now) {
        const int index = indexOf(view, k);
        now = index >= 0 ? keyOf(view, index) : LineKey();
        return index >= 0 && now.kind >= 0;
    };
    std::vector<LineKey> selected;
    for (auto& k : lines->selected) {
        LineKey now;
        if (again(k, now)) {
            selected.push_back(now);
        }
    }
    lines->selected = selected;
    std::vector<Edit> edits;
    int lost = 0;
    for (auto& e : lines->edits) {
        Edit now = e;
        if (!again(e.key, now.key)) {
            lost++;
            continue;
        }
        edits.push_back(now);
    }
    lines->edits = edits;
    preview(*lines);
    if (lost > 0) {
        m_notice->setText(tr("%n changed line(s) of %1 went in the recompute; their changes "
                             "are dropped.",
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

// ---- the edits

TaskLineDecor::Edit* TaskLineDecor::editOf(ViewLines& lines, TechDraw::DrawViewPart* view,
                                           int index, bool make)
{
    for (auto& e : lines.edits) {
        if (indexOf(view, e.key) == index) {
            return &e;
        }
    }
    if (!make) {
        return nullptr;
    }
    LineKey key = keyOf(view, index);
    if (key.kind < 0) {
        return nullptr;
    }
    Edit e;
    e.key = key;
    lines.edits.push_back(e);
    return &lines.edits.back();
}

void TaskLineDecor::applyEdit(const Edit& edit, LineFormat& lf)
{
    if (edit.number) {
        lf.setLineNumber(*edit.number);
    }
    if (edit.color) {
        lf.m_color = *edit.color;
    }
    if (edit.weight) {
        lf.m_weight = *edit.weight;
    }
    if (edit.visible) {
        lf.m_visible = *edit.visible;
    }
}

TechDraw::LineFormat TaskLineDecor::originalOf(TechDraw::DrawViewPart* view, ViewLines& lines,
                                               int index) const
{
    auto self = const_cast<TaskLineDecor*>(this);   // NOLINT  formatOf does not make here
    std::string record;
    if (self->formatOf(view, keyOf(view, index), &record, false, nullptr)) {
        auto it = lines.originals.find(record);
        if (it != lines.originals.end()) {
            return it->second;
        }
    }
    const std::string tag = record.size() > 2 ? record.substr(2) : std::string();
    if (!record.empty() && record.front() == 'g' && lines.created.count(tag)) {
        // made by the dialog: before it the edge had no format of its own
        auto vp = dynamic_cast<ViewProviderViewPart*>(QGIView::getViewProvider(view));
        LineFormat lf(Qt::SolidLine,
                      vp ? vp->LineWidth.getValue() : LineFormat::getDefEdgeWidth(),
                      LineFormat::getDefEdgeColor(), true);
        lf.setLineNumber(1);
        return lf;
    }
    return lookOf(view, index);
}

bool TaskLineDecor::changed(TechDraw::DrawViewPart* view, ViewLines& lines, int index) const
{
    for (auto& e : lines.edits) {
        if (indexOf(view, e.key) != index) {
            continue;
        }
        const LineFormat before = originalOf(view, lines, index);
        LineFormat after = before;
        applyEdit(e, after);
        return after.getLineNumber() != before.getLineNumber()
            || after.m_color != before.m_color
            || std::fabs(after.m_weight - before.m_weight) > 1e-9
            || after.m_visible != before.m_visible;
    }
    return false;
}

void TaskLineDecor::setField(const std::vector<int>& indexes, Field field, const QVariant& value)
{
    ViewLines* lines = linesOf(m_current);
    TechDraw::DrawViewPart* view = lines ? viewOf(*lines) : nullptr;
    if (!view || m_closed) {
        return;
    }
    for (int index : indexes) {
        Edit* e = editOf(*lines, view, index, true);
        if (!e) {
            continue;
        }
        switch (field) {
            case Field::Style:
                e->number = value.toInt();
                break;
            case Field::Color: {
                App::Color color;
                color.setValue<QColor>(value.value<QColor>());
                e->color = color;
                break;
            }
            case Field::Weight:
                e->weight = value.toDouble();
                break;
            case Field::Visible:
                e->visible = value.toBool();
                break;
        }
    }
    preview(*lines);
    refreshRows();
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
    // each edited line as its edit says, over its look before the dialog;
    // every other line the dialog has touched as it was
    std::set<std::string> touched;
    const std::vector<Edit> edits = lines.edits;
    for (auto& e : edits) {
        std::string record;
        LineFormat* lf = formatOf(view, e.key, &record, true, &lines);
        if (!lf) {
            continue;
        }
        remember(lines, record, *lf);
        *lf = lines.originals.at(record);
        applyEdit(e, *lf);
        touched.insert(record);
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
    // what each changed line is to look like, by the edge it is now
    struct Final
    {
        std::string name;
        std::map<int, LineFormat> geoms;               // by edge number
        std::map<std::string, LineFormat> cosmetics;   // by tag
        std::map<std::string, LineFormat> centres;     // by tag
    };
    std::vector<Final> finals;
    bool any = false;
    for (auto& lines : m_views) {
        TechDraw::DrawViewPart* view = viewOf(lines);
        if (!view) {
            continue;
        }
        Final f;
        f.name = lines.name;
        for (auto& e : lines.edits) {
            const int index = indexOf(view, e.key);
            if (index < 0 || !changed(view, lines, index)) {
                continue;
            }
            // the look before the dialog, the edit on it
            LineFormat lf = originalOf(view, lines, index);
            applyEdit(e, lf);
            if (e.key.kind == 0) {
                f.geoms[index] = lf;
            }
            else if (e.key.kind == 1) {
                f.cosmetics[e.key.tag] = lf;
            }
            else {
                f.centres[e.key.tag] = lf;
            }
            any = true;
        }
        finals.push_back(f);
    }
    // the drawing as it was before the dialog, so the step keeps that
    for (auto& lines : m_views) {
        putBack(lines);
    }
    if (!any) {
        return;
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
                                         widget->title(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);

    // the title names the view the list is on
    QPointer<Gui::TaskView::TaskBox> box(taskbox);
    QPointer<TaskLineDecor> lines(widget);
    QObject::connect(widget, &TaskLineDecor::currentViewChanged, widget, [box, lines]() {
        if (box && lines) {
            box->setHeaderText(lines->title());
        }
    });
    // its view gone while it is open (an undo of its making): it closes
    QObject::connect(widget, &TaskLineDecor::lostItsView, widget, [this]() {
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
    widget->accept();
    return true;
}

bool TaskDlgLineDecor::reject()
{
    widget->reject();
    return true;
}

#include <Mod/TechDraw/Gui/moc_TaskLineDecor.cpp>
