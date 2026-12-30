/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# include <algorithm>
# include <memory>
# include <cmath>
# include <sstream>
# include <QAbstractItemView>
# include <QIcon>
# include <QImage>
# include <QAbstractProxyModel>
# include <QApplication>
# include <QCheckBox>
# include <QCompleter>
# include <QHBoxLayout>
# include <QKeyEvent>
# include <QLabel>
# include <QListView>
# include <QMenu>
# include <QMouseEvent>
# include <QPainter>
# include <QPushButton>
# include <QRegularExpression>
# include <QShowEvent>
# include <QStandardItemModel>
# include <QStyle>
# include <QStyledItemDelegate>
# include <QTimer>
# include <QToolButton>
# include <QToolTip>
# include <QTreeWidget>
# include <QVBoxLayout>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/ParamRegistry.h>
#include <App/Property.h>
#include <App/PropertyStandard.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Tools.h>

#include "OmniSearchBox.h"
#include "Action.h"
#include "Application.h"
#include "BitmapFactory.h"
#include "CallTips.h"
#include "Command.h"
#include "CommandCompleter.h"
#include "Document.h"
#include "ExpressionCompleter.h"
#include "MainWindow.h"
#include "MDIView.h"
#include "PrefWidgets.h"
#include "QuantitySpinBox.h"
#include "Selection/Selection.h"
#include "Selection/SelectionView.h"
#include "ShortcutEditor.h"
#include "ShortcutManager.h"
#include "Tree.h"
#include "ViewProviderDocumentObject.h"
#include "Widgets.h"
#include "propertyeditor/PropertyItem.h"

using namespace Gui;
using namespace Gui::OmniSearch;
using App::ParamInfo;
using App::ParamRegistry;

namespace {

/** Two-line rows for the completer popups: icon, title, a grey description,
 * the shortcut or value on the right, and an arrow on a group command.
 */
class OmniItemDelegate : public QStyledItemDelegate
{
public:
    static constexpr int IconSize = 24;
    static constexpr int ArrowSize = 16;
    static constexpr int Margin = 4;

    explicit OmniItemDelegate(QObject *parent)
        : QStyledItemDelegate(parent)
    {}

    /** The shortcut on a command's row is a thing to click (register 1234):
     * drawn as a link under the pointer, and offered as "Set shortcut" where
     * there is none, on the row that is marked or under the pointer.
     */
    struct Pointer {
        QPersistentModelIndex row;  ///< under the pointer
        bool onShortcut = false;    ///< on its shortcut
    };
    Pointer pointer;

    static QByteArray command(const QModelIndex &index)
    {
        // the expression completer has a text in the same role, an object's or a
        // property's name: no command, and nothing to set a shortcut for
        const QVariant name = index.data(CommandListModel::CommandNameRole);
        return name.userType() == QMetaType::QByteArray ? name.toByteArray() : QByteArray();
    }

    /// What stands for the shortcut of a row, empty where nothing does
    QString shortcutText(const QModelIndex &index, bool marked) const
    {
        const QString keys = index.data(ShortcutRole).toString();
        if (!keys.isEmpty() || command(index).isEmpty() || !(marked || pointer.row == index))
            return keys;
        return OmniSearchEdit::tr("Set shortcut");
    }

    static QFont smallFont(QFont font)
    {
        font.setPointSizeF(font.pointSizeF() * 0.9);
        return font;
    }

    /** Where a click is one on the shortcut: as wide as its text and as high
     * as the row. On a group's row it ends before the arrow's own place.
     */
    QRect shortcutRect(const QAbstractItemView *view, const QModelIndex &index) const
    {
        if (command(index).isEmpty())
            return {};
        const QRect row = view->visualRect(index);
        const QString text = shortcutText(index, view->selectionModel()->isSelected(index));
        if (text.isEmpty())
            return {};
        const int width = std::max(24, QFontMetrics(smallFont(view->font())).horizontalAdvance(text)
                                           + 2 * Margin);
        const int right = isGroup(index) ? arrowHitRect(row).left() - 1 : row.right();
        return QRect(right - width + 1, row.top(), width, row.height());
    }

    /// Where a click is one on a group's arrow: the end of the row, as high
    static QRect arrowHitRect(const QRect &itemRect)
    {
        const int left = arrowRect(itemRect).left() - Margin;
        return QRect(left, itemRect.top(), itemRect.right() - left + 1, itemRect.height());
    }

#ifdef Q_OS_MACOS
    /// The style paints its arrow black there, whatever colour the row's text is
    static constexpr bool paintsOwnArrow = true;
#else
    static constexpr bool paintsOwnArrow = false;
#endif

    static void paintArrow(QPainter *painter, const QRect &rect, const QColor &color)
    {
        const QPointF middle = QRectF(rect).center();
        const qreal half = rect.height() / 4.0;
        painter->save();
        painter->setRenderHint(QPainter::Antialiasing);
        painter->setPen(Qt::NoPen);
        painter->setBrush(color);
        painter->drawPolygon(QPolygonF({middle + QPointF(-half / 2, -half),
                                        middle + QPointF(half / 2, 0),
                                        middle + QPointF(-half / 2, half)}));
        painter->restore();
    }

    static QRect arrowRect(const QRect &itemRect)
    {
        return QRect(itemRect.right() - Margin - ArrowSize,
                     itemRect.top() + (itemRect.height() - ArrowSize) / 2,
                     ArrowSize, ArrowSize);
    }

    static bool isGroup(const QModelIndex &index)
    {
        return index.data(IsGroupRole).toBool();
    }

    // WCAG contrast of two colours, 1 (none) to 21
    static double contrast(const QColor &a, const QColor &b)
    {
        auto luminance = [](const QColor &c) {
            auto lin = [](double v) {
                return v <= 0.03928 ? v / 12.92 : std::pow((v + 0.055) / 1.055, 2.4);
            };
            return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF());
        };
        double la = luminance(a);
        double lb = luminance(b);
        return (std::max(la, lb) + 0.05) / (std::min(la, lb) + 0.05);
    }

    /** What a marked row stands on, as it lands on the list. The style paints
     * its mark, and a style may paint none: Windows 11's own leaves the row as
     * it was (the ground's contrast to the list 1.00, whatever the row's
     * state), and nobody saw which row Return takes (register 1278). There the
     * row is filled with the palette's Highlight, as other styles do it, the
     * active one for a command not available too. Asked of what is painted, not
     * of the style's name: Windows 10's pale blue is told from the list by 1.27
     * and its grey by 1.41, and stay.
     */
    struct Mark {
        QColor ground;
        bool filled = false;  ///< by paint(), the style's own not being seen
    };

    static QColor highlightOf(const QStyleOptionViewItem &opt)
    {
        return opt.palette.color(QPalette::Active, QPalette::Highlight);
    }

    static Mark markOf(QStyle *style, const QStyleOptionViewItem &opt, const QWidget *widget)
    {
        constexpr double Seen = 1.15;
        // the list's own ground, which is the Normal group's under every row
        const QColor base = opt.palette.color(QPalette::Normal, QPalette::Base);
        auto painted = [&](bool filled) {
            QStyleOptionViewItem probe = opt;
            probe.rect = QRect(0, 0, 48, std::max(8, opt.rect.height()));
            QImage image(probe.rect.size(), QImage::Format_ARGB32_Premultiplied);
            image.fill(base);
            QPainter p(&image);
            if (filled)
                p.fillRect(probe.rect, highlightOf(opt));
            style->drawPrimitive(QStyle::PE_PanelItemViewItem, &probe, &p, widget);
            p.end();
            return image.pixelColor(probe.rect.center());
        };
        const QColor ground = painted(false);
        if (contrast(ground, base) >= Seen)
            return {ground, false};
        return {painted(true), true};
    }

    /* The text colour of the selected row. The palette's HighlightedText
     * is right only where the style paints the palette's Highlight behind
     * it. The native Windows style does not: its selected row is a pale
     * blue panel that the style itself writes on in the ordinary text
     * colour -- a substitution it makes inside its own item drawing, where
     * a delegate that lays its text out itself never sees it. So the
     * panel is painted once more, off screen, and looked at (markOf()): when the
     * highlighted text colour does not read on it and the ordinary one
     * does better, the ordinary one it is.
     *
     * A row of a command not available now is drawn in the Disabled group,
     * and there both colours can be dark while the style still paints the
     * selection in the active Highlight: the macOS style with no theme
     * (black and black on #084ad9, a contrast of 1.4) and Classic (on
     * #a5cdff, 1.8), measured on the mini, 2026-11-30. Any palette whose
     * disabled text colours are both dark does the same. So when neither of
     * the row's own colours reads, the Normal group's two are tried too, and
     * the one that reads best is used: a highlighted row is one the user is
     * about to pick, and has to be read before it is greyed.
     *
     * Each colour is judged as it lands, its alpha laid over the panel:
     * Classic's disabled colours are black at about a quarter, which the
     * contrast of the colour alone took for black on the blue, 12, where
     * what was drawn read at 1.8.
     *
     * A row taken to the Normal group keeps looking unavailable: its colour
     * goes on at 60% where that still reads at 3 or more (else whole), and
     * its icon stays the Disabled one (paint(), QIcon::Disabled) -- "a
     * command that is only inactive is listed greyed", docs/HandsOnQueue.md
     * entry 62.
     */
    static QColor selectedTextColor(const QColor &back, const QStyleOptionViewItem &opt,
                                    QPalette::ColorGroup cg)
    {
        const QColor highlighted = opt.palette.color(cg, QPalette::HighlightedText);
        const QColor ordinary = opt.palette.color(cg, QPalette::Text);
        // a colour as it lands on the panel: its alpha laid over it
        auto reads = [&back](const QColor &c) {
            const double a = c.alphaF();
            QColor landed = QColor::fromRgbF(c.redF() * a + back.redF() * (1 - a),
                                             c.greenF() * a + back.greenF() * (1 - a),
                                             c.blueF() * a + back.blueF() * (1 - a));
            return contrast(landed, back);
        };
        const double readable = 3.0;
        const double onHighlighted = reads(highlighted);
        QColor best = onHighlighted < readable && reads(ordinary) > onHighlighted
            ? ordinary : highlighted;
        if (reads(best) < readable && cg != QPalette::Normal) {
            QColor normal = best;
            for (QColor other : {opt.palette.color(QPalette::Normal, QPalette::HighlightedText),
                                 opt.palette.color(QPalette::Normal, QPalette::Text)}) {
                if (reads(other) > reads(normal))
                    normal = other;
            }
            QColor dimmed = normal;
            dimmed.setAlphaF(normal.alphaF() * 0.6);
            best = reads(dimmed) >= readable ? dimmed : normal;
        }
        return best;
    }

    /* `color` as it lands on `ground`, taken towards `ink` as far as it has to
     * be to read there: 3 to 1. The palettes' dim colours are for a word in an
     * empty field, black at a quarter in Classic, 1.8 on white; the rows have
     * their descriptions in it, and shortcuts to be clicked.
     */
    static QColor readableOn(const QColor &color, const QColor &ground, const QColor &ink)
    {
        auto over = [](const QColor &c, const QColor &below, double a) {
            return QColor::fromRgbF(c.redF() * a + below.redF() * (1 - a),
                                    c.greenF() * a + below.greenF() * (1 - a),
                                    c.blueF() * a + below.blueF() * (1 - a));
        };
        const QColor landed = over(color, ground, color.alphaF());
        const QColor full = over(ink, ground, ink.alphaF());
        constexpr int Steps = 20;
        for (int i = 0; i < Steps; ++i) {
            const QColor taken = over(full, landed, double(i) / Steps);
            if (contrast(taken, ground) >= 3.0)
                return taken;
        }
        return full;
    }

    // A row without a description is one line high. The object completer's
    // rows have one since docs/HandsOnQueue.md entry 165 (the <<label>> and
    // the old tooltip); its properties and the rest have none.
    QSize sizeHint(const QStyleOptionViewItem &option, const QModelIndex &index) const override
    {
        int text = QFontMetrics(option.font).height();
        if (!index.data(DescriptionRole).toString().isEmpty()) {
            text += QFontMetrics(smallFont(option.font)).height();
        }
        int h = std::max(text, IconSize) + 2 * Margin;
        return QSize(option.rect.width(), h);
    }

    void paint(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const override
    {
        QStyleOptionViewItem opt = option;
        initStyleOption(&opt, index);
        opt.text.clear();
        opt.icon = QIcon();

        QVariant activeVar = index.data(IsActiveRole);
        bool active = !activeVar.isValid() || activeVar.toBool();
        if (!active)
            opt.state &= ~QStyle::State_Enabled;

        const QWidget *widget = opt.widget;
        QStyle *style = widget ? widget->style() : QApplication::style();
        const bool selected = opt.state & QStyle::State_Selected;
        const Mark mark = selected ? markOf(style, opt, widget) : Mark();
        if (mark.filled)
            painter->fillRect(opt.rect, highlightOf(opt));
        style->drawPrimitive(QStyle::PE_PanelItemViewItem, &opt, painter, widget);

        QPalette::ColorGroup cg = active ? QPalette::Normal : QPalette::Disabled;
        QColor textColor = selected ? selectedTextColor(mark.ground, opt, cg)
                                    : opt.palette.color(cg, QPalette::Text);

        QRect r = opt.rect.adjusted(Margin, Margin, -Margin, -Margin);

        QIcon icon = qvariant_cast<QIcon>(index.data(Qt::DecorationRole));
        if (!icon.isNull()) {
            QRect iconRect(r.left(), r.top() + (r.height() - IconSize) / 2, IconSize, IconSize);
            icon.paint(painter, iconRect, Qt::AlignCenter,
                       active ? QIcon::Normal : QIcon::Disabled);
        }
        r.setLeft(r.left() + IconSize + Margin * 2);

        bool group = isGroup(index);
        if (group && paintsOwnArrow) {
            paintArrow(painter, arrowRect(opt.rect), textColor);
            r.setRight(arrowRect(opt.rect).left() - Margin);
        }
        else if (group) {
            QStyleOption arrow;
            arrow.rect = arrowRect(opt.rect);
            arrow.palette = opt.palette;
            if (mark.filled) {
                // the style draws it for the row it left unmarked
                for (auto role : {QPalette::Text, QPalette::WindowText, QPalette::ButtonText})
                    arrow.palette.setColor(role, textColor);
            }
            arrow.state = opt.state & (QStyle::State_Enabled | QStyle::State_Selected);
            style->drawPrimitive(QStyle::PE_IndicatorArrowRight, &arrow, painter, widget);
            r.setRight(arrowRect(opt.rect).left() - Margin);
        }

        if (!selected) {
            // The expression completer's model flags some rows by colour
            QVariant fg = index.data(Qt::ForegroundRole);
            if (fg.canConvert<QColor>() && fg.value<QColor>().isValid())
                textColor = fg.value<QColor>();
        }
        QColor dimColor = selected ? textColor : opt.palette.color(cg, QPalette::PlaceholderText);
        if (!dimColor.isValid())
            dimColor = textColor;
        if (!selected) {
            const QColor ground = opt.palette.color(QPalette::Normal, QPalette::Base);
            const QColor ink = opt.palette.color(QPalette::Normal, QPalette::Text);
            dimColor = readableOn(dimColor, ground, ink);
            // not paler than what stands under it
            if (!active)
                textColor = readableOn(textColor, ground, ink);
        }

        QString title = index.data(TitleRole).toString();
        if (title.isEmpty())
            title = index.data(Qt::DisplayRole).toString();
        // On its one line: a tooltip of several was cut through the middle
        QString desc = index.data(DescriptionRole).toString().simplified();
        QString right = shortcutText(index, selected);

        QFont titleFont = opt.font;
        const QFont descFont = smallFont(opt.font);
        QFontMetrics titleFM(titleFont);
        QFontMetrics smallFM(descFont);

        int textHeight = titleFM.height() + (desc.isEmpty() ? 0 : smallFM.height());
        int top = r.top() + (r.height() - textHeight) / 2;
        QRect titleRect(r.left(), top, r.width(), titleFM.height());
        QRect descRect(r.left(), top + titleFM.height(), r.width(), smallFM.height());

        painter->save();
        if (!right.isEmpty()) {
            const bool link = pointer.onShortcut && pointer.row == index;
            QFont rightFont = descFont;
            rightFont.setUnderline(link);
            painter->setFont(rightFont);
            QColor rightColor = dimColor;
            if (link) {
                rightColor = opt.palette.color(QPalette::Normal, QPalette::Link);
                if (selected || contrast(rightColor, opt.palette.color(QPalette::Base)) < 3.0)
                    rightColor = textColor;
            }
            painter->setPen(rightColor);
            int w = smallFM.horizontalAdvance(right) + Margin;
            QRect rightRect(titleRect.right() - w, titleRect.top(), w, titleRect.height());
            painter->drawText(rightRect, Qt::AlignRight | Qt::AlignVCenter, right);
            titleRect.setRight(rightRect.left() - Margin);
        }
        painter->setFont(titleFont);
        painter->setPen(textColor);
        painter->drawText(titleRect, Qt::AlignLeft | Qt::AlignVCenter,
                          titleFM.elidedText(title, Qt::ElideRight, titleRect.width()));
        if (!desc.isEmpty()) {
            painter->setFont(descFont);
            painter->setPen(dimColor);
            painter->drawText(descRect, Qt::AlignLeft | Qt::AlignVCenter,
                              smallFM.elidedText(desc, Qt::ElideRight, descRect.width()));
        }
        painter->restore();
    }
};

/* The list a completer shows its rows in, made here and not by
 * QCompleter::popup(). Qt lays a list out the moment it is turned into a
 * popup window, asking whatever delegate it has then for the size of EVERY
 * row, and the stock delegate answers by reading the row's icon: bringing
 * the box up for the first time loaded and rendered the icon of each
 * command there is, most of a second. With this delegate in place first a
 * row's size is that of its text, and an icon is made when its row is
 * painted.
 */
QAbstractItemView *makePopup(QCompleter *completer)
{
    // as QCompleter::popup() sets its own up
    auto listView = new QListView;
    listView->setEditTriggers(QAbstractItemView::NoEditTriggers);
    listView->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    listView->setSelectionBehavior(QAbstractItemView::SelectRows);
    listView->setSelectionMode(QAbstractItemView::SingleSelection);
    listView->setModelColumn(completer->completionColumn());
    listView->setItemDelegate(new OmniItemDelegate(listView));
    // setPopup() makes it a popup window, which is where the layout runs,
    // and then installs Qt's delegate: ours again after it
    completer->setPopup(listView);
    listView->setItemDelegate(new OmniItemDelegate(listView));
    return listView;
}

} // anonymous namespace

namespace Gui {

/// The property editor of a resolved property, as the property view would build it
class OmniPropertyPanel : public QWidget
{
    Q_OBJECT
public:
    explicit OmniPropertyPanel(QWidget *parent)
        : QWidget(parent)
    {
        auto layout = new QVBoxLayout(this);
        layout->setContentsMargins(0, 0, 0, 0);
        label = new QLabel(this);
        label->setTextFormat(Qt::PlainText);
        layout->addWidget(label);
        auto row = new QHBoxLayout;
        layout->addLayout(row);
        host = new QWidget(this);
        hostLayout = new QHBoxLayout(host);
        hostLayout->setContentsMargins(0, 0, 0, 0);
        row->addWidget(host, 1);
        exprButton = new QToolButton(this);
        exprButton->setText(QStringLiteral("f(x)"));
        exprButton->setToolTip(tr("Edit as expression"));
        exprButton->setCheckable(true);
        exprButton->setAutoRaise(true);
        row->addWidget(exprButton);
        connect(exprButton, &QToolButton::toggled, this, &OmniPropertyPanel::toggleExpression);
    }

    ~OmniPropertyPanel() override
    {
        clear();
    }

    bool isFor(App::Property *p) const
    {
        return item && p == prop;
    }

    /// props: every property to edit together (prop first); empty means prop alone
    void setProperty(App::Property *p, const App::SubObjectT &objT,
                     const std::vector<App::Property*> &props = {})
    {
        if (isFor(p))
            return;
        clear();
        prop = p;
        obj = objT;
        if (!prop)
            return;
        std::vector<App::Property*> all = props;
        if (all.empty())
            all.push_back(prop);
        count = all.size();

        const char *editorName = prop->getEditorName();
        if (!editorName || !editorName[0])
            editorName = "Gui::PropertyEditor::PropertyItem";
        item = static_cast<PropertyEditor::PropertyItem*>(
                PropertyEditor::PropertyItemFactory::instance().createPropertyItem(editorName));
        if (!item) {
            label->setText(tr("%1: no editor for property type %2")
                    .arg(QString::fromUtf8(prop->getName()),
                         QString::fromUtf8(prop->getTypeId().getName())));
            return;
        }
        item->setPropertyName(*prop);
        item->setPropertyData(all);

        QString title = count > 1 ? tr("%1 objects").arg(count) : containerTitle();
        label->setText(QStringLiteral("%1 . %2").arg(title, QString::fromUtf8(prop->getName())));
        label->setToolTip(QString::fromUtf8(prop->getDocumentation()));

        openTransaction();
        exprButton->setVisible(item->isBound());
        {
            QSignalBlocker blocker(exprButton);
            exprButton->setChecked(item->hasExpression());
        }
        buildEditor(exprButton->isChecked());
    }

    void clear()
    {
        if (editor) {
            editor->removeEventFilter(this);
            delete editor;
            editor = nullptr;
        }
        closeTransaction();
        delete item;
        item = nullptr;
        prop = nullptr;
        label->clear();
    }

    void focusEditor()
    {
        if (editor)
            editor->setFocus();
    }

Q_SIGNALS:
    /// Return pressed in the editor: the edit is done
    void finished();

protected:
    bool eventFilter(QObject *o, QEvent *e) override
    {
        if (e->type() == QEvent::KeyPress) {
            auto ke = static_cast<QKeyEvent*>(e);
            if ((ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter)
                    && ke->modifiers() == Qt::NoModifier) {
                // Let the editor commit (a spin box's editingFinished) first
                QTimer::singleShot(0, this, [this]() { Q_EMIT finished(); });
            }
        }
        return QWidget::eventFilter(o, e);
    }

private Q_SLOTS:
    void onValueChanged()
    {
        auto w = qobject_cast<QWidget*>(sender());
        if (!w || !item || !editor)
            return;
        applyValue(item->editorData(editor));
    }

    void onExpressionChanged()
    {
        if (!item || !editor)
            return;
        applyValue(item->expressionEditorData(editor));
    }

    void onUserEditValue(const QVariant &v)
    {
        applyValue(v);
    }

    void toggleExpression(bool on)
    {
        if (!item)
            return;
        buildEditor(on);
        focusEditor();
    }

private:
    void applyValue(const QVariant &v)
    {
        if (!item)
            return;
        try {
            item->setData(v);
        }
        catch (Base::Exception &e) {
            e.ReportException();
        }
    }

    void buildEditor(bool expression)
    {
        if (editor) {
            editor->removeEventFilter(this);
            delete editor;
            editor = nullptr;
        }
        if (!item)
            return;
        if (expression) {
            editor = item->createExpressionEditor(host, this, SLOT(onExpressionChanged()));
            if (editor)
                item->setExpressionEditorData(editor, item->data(1, Qt::EditRole));
        }
        else if (prop->testStatus(App::Property::UserEdit)) {
            auto w = item->createPropertyEditorWidget(host);
            w->setValue(PropertyEditor::PropertyItemAttorney::toString(item, item->data(1, Qt::EditRole)));
            connect(w, &PropertyEditor::PropertyEditorWidget::valueChanged,
                    this, &OmniPropertyPanel::onUserEditValue);
            editor = w;
        }
        else {
            editor = item->createEditor(host, this, SLOT(onValueChanged()));
            if (editor) {
                item->setEditorData(editor, item->data(1, Qt::EditRole));
                // A float written without the zeros its decimals would end
                // it with, a unit kept: "12 mm" (docs/HandsOnQueue.md entry
                // 125, "yes both, yes same rule"). The property view's own
                // editors keep their decimals. After the editor has its
                // value: the trim writes the text anew.
                QList<QWidget*> boxes = editor->findChildren<QWidget*>();
                boxes.prepend(editor);
                for (QWidget *w : boxes) {
                    if (auto box = qobject_cast<DoubleSpinBox*>(w))
                        box->setTrimTrailingZeros(true);
                    else if (auto box = qobject_cast<QuantitySpinBox*>(w))
                        box->setTrimTrailingZeros(true);
                }
                if (item->isReadOnly())
                    item->disableEditor(editor);
            }
        }
        if (!editor) {
            QString text = item->data(1, Qt::DisplayRole).toString();
            if (prop->isDerivedFrom(App::PropertyFloat::getClassTypeId()))
                text = trimTrailingZeros(text, QLocale());
            auto l = new QLabel(text, host);
            l->setTextFormat(Qt::PlainText);
            editor = l;
        }
        editor->installEventFilter(this);
        for (auto child : editor->findChildren<QWidget*>())
            child->installEventFilter(this);
        hostLayout->addWidget(editor);
        editor->show();
    }

    // What the property belongs to, spelled the way the box addresses it
    QString containerTitle() const
    {
        auto parent = prop->getContainer();
        if (auto doc = Base::freecad_dynamic_cast<App::Document>(parent))
            return QString::fromUtf8(doc->getName()) + QStringLiteral("#");
        if (auto view = Base::freecad_dynamic_cast<MDIView>(parent)) {
            auto doc = view->getAppDocument();
            std::string name = view->getPersistentName();
            if (name.empty())
                name = "ActiveView";
            return (doc ? QString::fromUtf8(doc->getName()) : QString())
                + QStringLiteral("#.") + QString::fromUtf8(name.c_str());
        }
        QString title = QString::fromUtf8(obj.getSubObjectFullName().c_str());
        if (Base::freecad_dynamic_cast<ViewProviderDocumentObject>(parent))
            title += QStringLiteral(".ViewObject");
        return title;
    }

    App::Document *document() const
    {
        if (!prop)
            return nullptr;
        auto parent = prop->getContainer();
        if (auto doc = Base::freecad_dynamic_cast<App::Document>(parent))
            return doc;
        if (auto view = Base::freecad_dynamic_cast<MDIView>(parent))
            return view->getAppDocument();
        App::DocumentObject *object = Base::freecad_dynamic_cast<App::DocumentObject>(parent);
        if (!object) {
            if (auto view = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(parent))
                object = view->getObject();
        }
        if (object && object->isAttachedToDocument())
            return object->getDocument();
        return nullptr;
    }

    // As PropertyEditor::openEditor() and closeTransaction(): the edit is
    // one undo step, and the document recomputes when it ends.
    void openTransaction()
    {
        auto &app = App::GetApplication();
        if (app.getActiveTransaction())
            return;
        auto doc = document();
        if (!doc || doc->hasPendingTransaction())
            return;
        std::ostringstream str;
        str << tr("Edit").toUtf8().constData() << ' ';
        if (count > 1)
            str << count << ' ' << tr("objects").toUtf8().constData();
        else if (auto object = obj.getObject())
            str << object->Label.getValue();
        else
            str << tr("document").toUtf8().constData();
        str << ' ' << prop->getName();
        // Kept over the inputs typed into the editor, closed with it
        // (docs/MultiViewEdit.md sec 12.2 rule 5)
        transactionID = app.setActiveTransaction(str.str().c_str(), true);
        docT = doc;
    }

    void closeTransaction()
    {
        int tid = 0;
        auto &app = App::GetApplication();
        if (transactionID && app.getActiveTransaction(&tid) && tid == transactionID) {
            try {
                if (auto doc = docT.getDocument()) {
                    if (!doc->isTransactionEmpty()
                            && !doc->testStatus(App::Document::Recomputing)
                            && doc->mustExecute())
                        doc->recompute();
                }
            }
            catch (Base::Exception &e) {
                e.ReportException();
            }
            app.closeActiveTransaction();
        }
        transactionID = 0;
    }

    QLabel *label = nullptr;
    QWidget *host = nullptr;
    QHBoxLayout *hostLayout = nullptr;
    QToolButton *exprButton = nullptr;
    PropertyEditor::PropertyItem *item = nullptr;
    QWidget *editor = nullptr;
    App::Property *prop = nullptr;
    App::SubObjectT obj;
    App::DocumentT docT;
    int transactionID = 0;
    size_t count = 0;
};

/** The colour of a panel's quiet lines, as a style sheet. A disabled label
 * takes the style's disabled grey, which on Classic's ground is 1.6:1 (#bebebe
 * on #efefef). Two thirds of the way from the box's ground to the title's
 * text reads in every theme (665). The title's, not the line's own: the
 * line's is what this writes.
 */
static QString quietSheet(const QLabel *title)
{
    const QColor ink = title->palette().color(QPalette::WindowText);
    const QWidget *window = title->window();
    const QColor ground = window->palette().color(window->backgroundRole());
    auto mix = [](int a, int b) { return b + (a - b) * 2 / 3; };
    const QColor grey(mix(ink.red(), ground.red()),
                      mix(ink.green(), ground.green()),
                      mix(ink.blue(), ground.blue()));
    return QStringLiteral("color: %1;").arg(grey.name());
}

/// The editor of a chosen parameter, built from its proxy, applying as it changes
class OmniParamPanel : public QWidget
{
    Q_OBJECT
public:
    explicit OmniParamPanel(QWidget *parent)
        : QWidget(parent)
    {
        auto layout = new QVBoxLayout(this);
        layout->setContentsMargins(0, 0, 0, 0);
        label = new QLabel(this);
        label->setTextFormat(Qt::PlainText);
        layout->addWidget(label);
        pathLabel = new QLabel(this);
        pathLabel->setTextFormat(Qt::PlainText);
        pathLabel->setWordWrap(true);
        layout->addWidget(pathLabel);
        auto row = new QHBoxLayout;
        layout->addLayout(row);
        host = new QWidget(this);
        hostLayout = new QHBoxLayout(host);
        hostLayout->setContentsMargins(0, 0, 0, 0);
        row->addWidget(host, 1);
        resetButton = new QPushButton(tr("Reset"), this);
        resetButton->setToolTip(tr("Remove the stored value so the default applies"));
        row->addWidget(resetButton);
        connect(resetButton, &QPushButton::clicked, this, &OmniParamPanel::reset);
    }

    void setParam(const ParamInfo *p)
    {
        if (p == info && editor)
            return;
        clear();
        info = p;
        if (!info)
            return;
        label->setText(QString::fromUtf8(info->displayPath().c_str()));
        QString doc = QCoreApplication::translate(info->className, info->doc);
        QString tip = QString::fromUtf8(info->fullPath().c_str());
        if (!doc.isEmpty())
            tip += QStringLiteral("\n\n") + doc;
        label->setToolTip(tip);
        QString title = QCoreApplication::translate(info->className, info->title);
        QString def = QString::fromUtf8(info->defaultValue.c_str());
        editor = createParamEditor(*info, host);
        if (!editor) {
            editor = new QLabel(tr("No editor"), host);
        }
        else if (auto pref = dynamic_cast<PrefWidget*>(editor)) {
            // Save on every change: the effect is the point of editing here
            pref->initAutoSave(QVariant(), true);
        }
        // A check box already carries the title as its text
        if (auto check = qobject_cast<QCheckBox*>(editor)) {
            if (check->text() == title)
                title.clear();
        }
        greyDefaultLine();
        pathLabel->setText(title.isEmpty()
                ? tr("default: %1").arg(def)
                : tr("%1    default: %2").arg(title, def));
        editor->installEventFilter(this);
        for (auto child : editor->findChildren<QWidget*>())
            child->installEventFilter(this);
        hostLayout->addWidget(editor);
        editor->show();
    }

    void clear()
    {
        delete editor;
        editor = nullptr;
        info = nullptr;
        label->clear();
        pathLabel->clear();
    }

    void focusEditor()
    {
        if (editor)
            editor->setFocus();
    }

    /// The "default:" line is greyed by its colour, not by disabling it
    void greyDefaultLine()
    {
        const QString sheet = quietSheet(label);
        if (pathLabel->styleSheet() != sheet)
            pathLabel->setStyleSheet(sheet);
    }

Q_SIGNALS:
    void finished();

protected:
    bool eventFilter(QObject *o, QEvent *e) override
    {
        if (e->type() == QEvent::KeyPress) {
            auto ke = static_cast<QKeyEvent*>(e);
            if ((ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter)
                    && ke->modifiers() == Qt::NoModifier) {
                QTimer::singleShot(0, this, [this]() { Q_EMIT finished(); });
            }
        }
        return QWidget::eventFilter(o, e);
    }

private Q_SLOTS:
    void reset()
    {
        if (!info)
            return;
        ParamRegistry::instance().reset(*info);
        if (auto pref = dynamic_cast<PrefWidget*>(editor))
            pref->onRestore();
    }

private:
    QLabel *label = nullptr;
    QLabel *pathLabel = nullptr;
    QWidget *host = nullptr;
    QHBoxLayout *hostLayout = nullptr;
    QPushButton *resetButton = nullptr;
    QWidget *editor = nullptr;
    const ParamInfo *info = nullptr;
};

// ---------------------------------------------------------------------------
// The shortcut's editor, shown for a command row (register 1234)

/** The field that takes the new keys.
 *
 * As the parameters' editors do, it ends with Return, which closes the box,
 * and is left with Tab; Escape closes the box too. Those three alone are no
 * shortcut's here; with a modifier they are, as every other key is. Qt has a
 * line edit give up Shift+Tab as well, and calls its key Backtab: it is
 * recorded as the Shift+Tab a shortcut is written as.
 */
class OmniShortcutKeys : public AccelLineEdit
{
    Q_OBJECT
public:
    using AccelLineEdit::AccelLineEdit;

Q_SIGNALS:
    void entered();
    void escaped();
    void left();

protected:
    bool event(QEvent *e) override
    {
        if (e->type() == QEvent::KeyPress) {
            auto ke = static_cast<QKeyEvent*>(e);
            const bool alone = !(ke->modifiers() & ~Qt::KeypadModifier);
            switch (ke->key()) {
            case Qt::Key_Return:
            case Qt::Key_Enter:
                if (!alone)
                    break;
                e->accept();
                Q_EMIT entered();
                return true;
            case Qt::Key_Escape:
                if (!alone)
                    break;
                Q_EMIT escaped();
                e->ignore();  // the box's
                return true;
            case Qt::Key_Tab:
            case Qt::Key_Backtab: {
                if (alone)
                    break;
                QKeyEvent tab(QEvent::KeyPress, Qt::Key_Tab, ke->modifiers());
                keyPressEvent(&tab);
                e->accept();
                return true;
            }
            default:
                break;
            }
        }
        return AccelLineEdit::event(e);
    }

    void focusInEvent(QFocusEvent *e) override
    {
        restart();
        AccelLineEdit::focusInEvent(e);
    }

    void focusOutEvent(QFocusEvent *e) override
    {
        AccelLineEdit::focusOutEvent(e);
        if (e->reason() != Qt::PopupFocusReason)
            Q_EMIT left();
    }
};

/** The shortcut of a command, applied without a button as a parameter is. Not
 * at each key, though: two keys one after the other are one shortcut ("P, J"),
 * and only the user knows whether another is to come. So they are the
 * command's once the field is left or ended with Return, or four are pressed,
 * the most there can be.
 */
class OmniShortcutPanel : public QWidget
{
    Q_OBJECT
public:
    explicit OmniShortcutPanel(QWidget *parent)
        : QWidget(parent)
    {
        auto layout = new QVBoxLayout(this);
        layout->setContentsMargins(0, 0, 0, 0);

        auto head = new QHBoxLayout;
        layout->addLayout(head);
        icon = new QLabel(this);
        head->addWidget(icon);
        title = new QLabel(this);
        title->setObjectName(QStringLiteral("OmniShortcutTitle"));
        title->setTextFormat(Qt::PlainText);
        title->setWordWrap(true);
        head->addWidget(title, 1);
        now = new QLabel(this);
        now->setObjectName(QStringLiteral("OmniShortcutNow"));
        now->setTextFormat(Qt::PlainText);
        layout->addWidget(now);
        place = new QLabel(this);
        place->setObjectName(QStringLiteral("OmniShortcutPlace"));
        place->setTextFormat(Qt::PlainText);
        place->setWordWrap(true);
        layout->addWidget(place);

        auto row = new QHBoxLayout;
        layout->addLayout(row);
        keys = new OmniShortcutKeys(this);
        keys->setObjectName(QStringLiteral("OmniShortcutKeys"));
        row->addWidget(keys, 1);
        reset = button(tr("Reset"), QStringLiteral("OmniShortcutReset"), row);
        reset->setToolTip(tr("Give the command its default shortcut again"));

        hint = new QLabel(this);
        hint->setObjectName(QStringLiteral("OmniShortcutHint"));
        hint->setTextFormat(Qt::PlainText);
        hint->setWordWrap(true);
        layout->addWidget(hint);

        others = new QWidget(this);
        auto othersLayout = new QVBoxLayout(others);
        othersLayout->setContentsMargins(0, 0, 0, 0);
        othersLabel = new QLabel(others);
        othersLabel->setObjectName(QStringLiteral("OmniShortcutOthersLabel"));
        othersLabel->setTextFormat(Qt::PlainText);
        othersLabel->setWordWrap(true);
        othersLayout->addWidget(othersLabel);
        auto listRow = new QHBoxLayout;
        othersLayout->addLayout(listRow);
        list = new QTreeWidget(others);
        list->setObjectName(QStringLiteral("OmniShortcutOthers"));
        list->setRootIsDecorated(false);
        list->setColumnCount(2);
        listRow->addWidget(list, 1, Qt::AlignTop);
        auto order = new QVBoxLayout;
        listRow->addLayout(order);
        up = button(tr("Up"), QStringLiteral("OmniShortcutUp"), order);
        down = button(tr("Down"), QStringLiteral("OmniShortcutDown"), order);
        up->setEnabled(false);
        down->setEnabled(false);
        order->addStretch(1);
        layout->addWidget(others);

        editor = new ShortcutEditor({nullptr, keys, reset, nullptr, nullptr, place}, this);
        // What else has the keys is said at once, before they are the command's
        ShortcutEditor::initOrderList(list, up, down, [this]() { return keys->text(); });
        connect(keys, &QLineEdit::textChanged, this, [this]() {
            if (strokes() == MaxStrokes)
                editor->apply();
            refresh();
        });
        connect(ShortcutManager::instance(), &ShortcutManager::priorityChanged,
                this, &OmniShortcutPanel::refresh);
        connect(editor, &ShortcutEditor::done, this, &OmniShortcutPanel::refresh);
        connect(keys, &OmniShortcutKeys::left, this, [this]() { editor->apply(); });
        connect(keys, &OmniShortcutKeys::escaped, this, [this]() { keys->setText(editor->keys()); });
        connect(keys, &OmniShortcutKeys::entered, this, [this]() {
            editor->apply();
            Q_EMIT finished();
        });
    }

    void setCommand(const QByteArray &name)
    {
        // The list of who has the keys knows the commands with an action only
        if (!actionsMade) {
            actionsMade = true;
            ShortcutEditor::makeActions(this);
        }
        clearCommand();
        auto cmd = Application::Instance->commandManager().getCommandByName(name.constData());
        if (!cmd)
            return;
        editor->setCommand(name);
        keys->restart();
        before = editor->keys();
        const int size = style()->pixelMetric(QStyle::PM_SmallIconSize, nullptr, this);
        const QIcon pixmap = cmd->getPixmap() ? BitmapFactory().iconFromTheme(cmd->getPixmap())
                                              : QIcon();
        icon->setPixmap(pixmap.pixmap(QSize(size, size), devicePixelRatioF()));
        icon->setVisible(!pixmap.isNull());
        title->setText(Action::commandMenuText(cmd));
        title->setToolTip(Action::commandToolTip(cmd));
        byDefault = QKeySequence(QString::fromUtf8(cmd->getAccel()))
                        .toString(QKeySequence::NativeText);
        greyQuietLines();
        refresh();
    }

    void clearCommand()
    {
        editor->apply();  // the field is left
        editor->setCommand(QByteArray());
        list->clear();
    }

    void focusEditor() { keys->setFocus(); }

    void greyQuietLines()
    {
        const QString sheet = quietSheet(title);
        for (auto label : {now, place, hint}) {
            if (label->styleSheet() != sheet)
                label->setStyleSheet(sheet);
        }
    }

Q_SIGNALS:
    /// Done with, whether anything was set or not
    void finished();
    /// It shows more or less than before
    void resized();

protected:
    // macOS has Tab pass over buttons, unless the user set it otherwise. Here
    // it is the way to them, on every system.
    bool focusNextPrevChild(bool next) override
    {
        // The keys are set first: that may be what enables the next stop
        if (keys->hasFocus())
            editor->apply();
        const std::vector<QWidget*> stops {keys, reset, list, up, down};
        const int count = static_cast<int>(stops.size());
        int at = -1;
        for (int i = 0; i < count; ++i) {
            if (stops[i]->hasFocus())
                at = i;
        }
        for (int i = at + (next ? 1 : -1); at >= 0 && i >= 0 && i < count; i += next ? 1 : -1) {
            if (stops[i]->isEnabled() && stops[i]->isVisible()) {
                stops[i]->setFocus(next ? Qt::TabFocusReason : Qt::BacktabFocusReason);
                return true;
            }
        }
        return QWidget::focusNextPrevChild(next);
    }

private:
    template<class Layout>
    QPushButton *button(const QString &text, const QString &name, Layout *layout)
    {
        auto b = new QPushButton(text, this);
        b->setObjectName(name);
        b->setAutoDefault(true);  // Return on it is a press, as in a dialog
        layout->addWidget(b);
        return b;
    }

    static constexpr int MaxStrokes = 4;
    int strokes() const { return QKeySequence(keys->text()).count(); }

    void refresh()
    {
        if (editor->commandName().isEmpty())
            return;
        auto said = [](const QString &text) { return text.isEmpty() ? tr("none") : text; };
        // What it had before stays to be read: an edit here is not undone
        now->setText(QKeySequence(editor->keys()) == QKeySequence(before)
                ? tr("default: %1").arg(said(byDefault))
                : tr("was %1    default: %2").arg(said(before), said(byDefault)));

        ShortcutEditor::fillOrderList(list, keys->text());
        bool other = false;
        bool itself = false;
        for (int i = 0; i < list->topLevelItemCount(); ++i) {
            if (list->topLevelItem(i)->data(0, Qt::UserRole).toByteArray() != editor->commandName())
                other = true;
            else
                itself = true;
        }
        const QString shown = QKeySequence(keys->text()).toString(QKeySequence::NativeText);
        othersLabel->setText((itself ? tr("On %1, the first one runs:")
                                     : tr("Also on %1, the first one runs:")).arg(shown));
        others->setVisible(other);
        // One alone, before the keys are this command's too, is in no order
        up->setVisible(list->topLevelItemCount() > 1);
        down->setVisible(list->topLevelItemCount() > 1);
        // up to four rows, and no more room taken than there are
        const int rows = std::clamp(list->topLevelItemCount(), 1, 4);
        const int height = std::max(list->sizeHintForRow(0), fontMetrics().height());
        list->setFixedHeight(rows * height + 2 * list->frameWidth() + 2);

        if (!editor->isPending())
            hint->setText(tr("Press the new keys, or Backspace for none."));
        else if (keys->isNone())
            hint->setText(tr("No shortcut: Enter or Tab sets that, Escape leaves it as it was."));
        else
            hint->setText(tr("%1, ... another key makes a sequence. Enter or Tab sets it, "
                             "Escape leaves it as it was.").arg(shown));
        Q_EMIT resized();
    }

    QLabel *icon = nullptr;
    QLabel *title = nullptr;
    QLabel *now = nullptr;
    QLabel *place = nullptr;
    QLabel *hint = nullptr;
    QLabel *othersLabel = nullptr;
    QWidget *others = nullptr;
    QTreeWidget *list = nullptr;
    OmniShortcutKeys *keys = nullptr;
    QPushButton *reset = nullptr;
    QPushButton *up = nullptr;
    QPushButton *down = nullptr;
    ShortcutEditor *editor = nullptr;
    QString before;     ///< the command's keys as the editor opened
    QString byDefault;
    bool actionsMade = false;
};

} // namespace Gui

// ---------------------------------------------------------------------------
// OmniSearchEdit

OmniSearchEdit::OmniSearchEdit(QWidget *parent)
    : QLineEdit(parent)
{
    setPlaceholderText(tr("/name objects and properties, /cmd commands, /param parameters, /key shortcuts"));
    setupChooser();
    setupCommands();
    setupParams();
    setupKeys();
    setupMembers();
    setupErrors();
    connect(this, &QLineEdit::textEdited, this, &OmniSearchEdit::onTextEdited);
}

OmniSearchEdit::~OmniSearchEdit() = default;

// A row of the chooser that names an object: picking it is picking the object
static const int ChooserObjectRole = Qt::UserRole + 200;
// A row of the chooser that is an item confirmed before: its mode (an int)
// and its key, see OmniSearch::RecentItem. Picking it is confirming it again.
static const int ChooserRecentModeRole = Qt::UserRole + 201;
static const int ChooserRecentKeyRole = Qt::UserRole + 202;
// A row of the "/error" list: the document and the internal name of the
// object in error (docs/HandsOnQueue.md entry 165)
static const int ErrorDocumentRole = Qt::UserRole + 203;
static const int ErrorObjectRole = Qt::UserRole + 204;

void OmniSearchEdit::setupChooser()
{
    chooserModel = new QStandardItemModel(this);
    // Unfiltered: the rows are the answer already, made by fillChooser()
    // for the text as it stands -- the modes it could be, and the objects.
    chooser = new QCompleter(chooserModel, this);
    chooser->setWidget(this);
    chooser->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    chooser->setCaseSensitivity(Qt::CaseInsensitive);
    // room for the modes and every recent item without scrolling
    chooser->setMaxVisibleItems(5 + MaxRecentItems);
    makePopup(chooser);
    chooser->popup()->installEventFilter(this);
    chooser->popup()->viewport()->setMouseTracking(true);
    chooser->popup()->viewport()->installEventFilter(this);
    connect(chooser, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                const bool recent = index.data(ChooserRecentModeRole).isValid();
                activateChooserRow(index);
                // A recent item is carried out by the pick; the Return that
                // made it must not be taken for a second one. Set after,
                // since a recent object puts its text into the edit, which
                // clears the flag.
                if (recent)
                    justActivated = true;
            });
    fillChooser();
}

// A row of the chooser picked, by a click, Return or Tab
void OmniSearchEdit::activateChooserRow(const QModelIndex &index)
{
    const QVariant recent = index.data(ChooserRecentModeRole);
    if (recent.isValid()) {
        const QString key = index.data(ChooserRecentKeyRole).toString();
        switch (static_cast<Mode>(recent.toInt())) {
        case Mode::Command:
            if (index.data(IsActiveRole).toBool())
                Q_EMIT commandChosen(key.toLatin1());
            break;
        case Mode::Param:
            if (const auto info = ParamListModel::infoOf(index))
                Q_EMIT paramChosen(info);
            break;
        default:
            // The text it was confirmed with, and Return on it
            setInputText(key);
            hidePopups();
            Q_EMIT enterPressed();
            break;
        }
        return;
    }
    const bool object = index.data(ChooserObjectRole).toBool();
    setInputText(index.data(chooser->completionRole()).toString());
    if (object)
        activateObject();
}

/* The items last confirmed in the box, above the modes, while the text is
 * the lone slash the box comes up with -- "keep the last 10 confirmed
 * searched items on the list when it first pop up. once typing is going,
 * then no need for those recent list" (docs/HandsOnQueue.md entry 62).
 *
 * A row looks as it does in its own list: a command with its icon, title
 * and shortcut, greyed while it cannot run; a parameter with its value; an
 * object or a property by the text it was asked for with. What cannot be
 * found now is left out -- a command of a module not loaded, a parameter
 * no longer defined, a query that names nothing in what is open -- and
 * stays kept: it is back when it can be found again.
 */
void OmniSearchEdit::appendRecentRows()
{
    if (!cmdModel || !paramModel)
        return;
    const std::vector<RecentItem> items = recentItems();
    if (items.empty())
        return;
    bool commandsRead = false, paramsRead = false;
    const auto locals = localObjects();
    for (const RecentItem &recent : items) {
        std::unique_ptr<QStandardItem> item;
        switch (recent.mode) {
        case Mode::Command: {
            if (!commandsRead) {
                cmdModel->update();
                commandsRead = true;
            }
            const QByteArray name = recent.key.toLatin1();
            for (int row = 0; row < cmdModel->rowCount(); ++row) {
                const QModelIndex index = cmdModel->index(row, 0);
                if (index.data(CommandListModel::CommandNameRole).toByteArray() != name)
                    continue;
                const QString title = index.data(TitleRole).toString();
                item = std::make_unique<QStandardItem>(title);
                item->setData(title, TitleRole);
                item->setData(name, CommandListModel::CommandNameRole);
                item->setData(index.data(DescriptionRole), DescriptionRole);
                item->setData(index.data(ShortcutRole), ShortcutRole);
                item->setData(index.data(IsActiveRole), IsActiveRole);
                item->setData(index.data(Qt::DecorationRole), Qt::DecorationRole);
                break;
            }
            break;
        }
        case Mode::Param: {
            if (!paramsRead) {
                paramModel->refresh();
                paramsRead = true;
            }
            for (int row = 0; row < paramModel->rowCount(); ++row) {
                const QModelIndex index = paramModel->index(row, 0);
                if (index.data(ParamPathRole).toString() != recent.key)
                    continue;
                const QString title = index.data(TitleRole).toString();
                item = std::make_unique<QStandardItem>(title);
                item->setData(title, TitleRole);
                item->setData(index.data(DescriptionRole), DescriptionRole);
                item->setData(index.data(ParamValueRole), ShortcutRole);
                item->setData(index.data(ParamInfoRole), ParamInfoRole);
                break;
            }
            break;
        }
        default: {
            const Input asked = parseInput(recent.key);
            ObjectMatch match;
            if (asked.mode != Mode::Object || !owner()
                    || !resolveObject(asked.query, owner(), match, &locals))
                break;
            item = std::make_unique<QStandardItem>(recent.key);
            item->setData(asked.query, TitleRole);
            QString what;
            if (match.prop)
                what = QString::fromLatin1(match.prop->getTypeId().getName());
            else if (auto obj = match.obj.getSubObject())
                what = QString::fromUtf8(obj->Label.getValue());
            item->setData(what, DescriptionRole);
            break;
        }
        }
        if (!item)
            continue;
        item->setData(static_cast<int>(recent.mode), ChooserRecentModeRole);
        item->setData(recent.key, ChooserRecentKeyRole);
        chooserModel->appendRow(item.release());
    }
}

/* The chooser's rows for the text as it stands. A mode is listed while the
 * text is the beginning of its prefix. Where the text is the beginning of a
 * keyword and no more ("/c", "/par") it is as likely the beginning of an
 * object's name, and the objects it matches follow: "/c" lists /cmd and
 * Cube. A keyword in full is the keyword; an object of that name is asked
 * for with the space, "/ cmd".
 */
void OmniSearchEdit::fillChooser()
{
    chooserModel->clear();
    // The recent items first, the modes after them ("omni search recent
    // items come before the three modes", docs/HandsOnQueue.md entry 62):
    // the row the box comes up on is then the item confirmed last, and
    // Return on the box as it comes up carries that out again.
    if (text() == QLatin1String("/"))
        appendRecentRows();
    const QString typed = text().startsWith(QLatin1Char('/')) ? text() : QStringLiteral("/");
    struct Row { Mode mode; const char *title; QString desc; };
    const Row rows[] = {
        {Mode::Object, "/", tr("Documents, objects, sub-objects and properties")},
        {Mode::Command, "/cmd", tr("Commands")},
        {Mode::Param, "/param", tr("Application parameters")},
        {Mode::Key, "/key", tr("Commands by their shortcut")},
        {Mode::Error, "/error", tr("Objects in error")},
    };
    for (const auto &row : rows) {
        const QString prefix = QString::fromLatin1(modePrefix(row.mode));
        if (!prefix.startsWith(typed, Qt::CaseInsensitive))
            continue;
        auto item = new QStandardItem(prefix);
        item->setData(QString::fromLatin1(row.title), TitleRole);
        item->setData(row.desc, DescriptionRole);
        item->setData(prefix, SearchTextRole);
        chooserModel->appendRow(item);
    }
    if (!input.withObjects || !listCompleter || !owner())
        return;
    static const int MaxObjects = 50;
    int start = 0, end = 0;
    QStringList details;
    const QString &word = input.objectQuery;
    const QStringList names = listCompleter->completionsFor(word, word.size(), start, end, &details);
    const auto locals = localObjects();
    int listed = 0;
    for (int i = 0; i < names.size() && listed < MaxObjects; ++i) {
        const QString name = word.left(start) + names[i] + word.mid(end);
        // The completer is the expression completer, and offers units and
        // functions as well. Only what the box can resolve is a row here.
        ObjectMatch match;
        if (!resolveObject(name, owner(), match, &locals))
            continue;
        ++listed;
        const QString full = QStringLiteral("/") + name;
        auto item = new QStandardItem(full);
        item->setData(name, TitleRole);
        // The tooltip on one line, as the object popup's description has it:
        // the <<label>> first (docs/HandsOnQueue.md entry 165)
        item->setData(i < details.size()
                          ? details[i].split(QLatin1Char('\n'), Qt::SkipEmptyParts)
                                .join(QStringLiteral("  "))
                          : QString(),
                      DescriptionRole);
        item->setData(full, SearchTextRole);
        item->setData(true, ChooserObjectRole);
        chooserModel->appendRow(item);
    }
}

void OmniSearchEdit::setupCommands()
{
    static_assert(int(CommandListModel::SearchTextRole) == int(OmniSearch::SearchTextRole),
                  "the omni roles must line up with CommandListModel's");
    static_assert(int(CommandListModel::IsGroupRole) == int(OmniSearch::IsGroupRole),
                  "the omni roles must line up with CommandListModel's");
    cmdModel = new CommandListModel(this);
    cmdFilter = new KeywordFilterModel(this);
    cmdFilter->setSourceModel(cmdModel);
    cmdCompleter = new QCompleter(cmdFilter, this);
    cmdCompleter->setWidget(this);
    cmdCompleter->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    makePopup(cmdCompleter);
    cmdCompleter->popup()->installEventFilter(this);
    cmdCompleter->popup()->viewport()->setMouseTracking(true);
    cmdCompleter->popup()->viewport()->installEventFilter(this);
    connect(cmdCompleter, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                justActivated = true;
                if (index.data(IsActiveRole).toBool())
                    Q_EMIT commandChosen(index.data(CommandListModel::CommandNameRole).toByteArray());
            });
}

void OmniSearchEdit::setupParams()
{
    paramModel = new ParamListModel(this);
    paramFilter = new KeywordFilterModel(this);
    paramFilter->setSourceModel(paramModel);
    paramCompleter = new QCompleter(paramFilter, this);
    paramCompleter->setWidget(this);
    paramCompleter->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    makePopup(paramCompleter);
    paramCompleter->popup()->installEventFilter(this);
    connect(paramCompleter, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                justActivated = true;
                if (auto info = ParamListModel::infoOf(index))
                    Q_EMIT paramChosen(info);
            });
}

// The members of a document ("#.") or of one of its views ("#.View1."):
// the expression completer's model has no row for either, so their tails
// are completed from OmniSearch::documentMembers() instead.
namespace {

/** The commands that have a shortcut, found by it and by nothing else: as it
 * is written on this system and by the plain names of the keys, "ctrl+n".
 * "V, F" is one shortcut of two keys, so its space parts no words.
 */
class ShortcutFilterModel : public KeywordFilterModel
{
public:
    using KeywordFilterModel::KeywordFilterModel;

protected:
    bool filterAcceptsRow(int sourceRow, const QModelIndex &sourceParent) const override
    {
        const QModelIndex index = sourceModel()->index(sourceRow, 0, sourceParent);
        return matchShortcut(index.data(ShortcutRole).toString(), keywords());
    }
};

} // namespace

void OmniSearchEdit::setupKeys()
{
    keyFilter = new ShortcutFilterModel(this);
    keyFilter->setSourceModel(cmdModel);
    keyCompleter = new QCompleter(keyFilter, this);
    keyCompleter->setWidget(this);
    keyCompleter->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    makePopup(keyCompleter);
    keyCompleter->popup()->installEventFilter(this);
    keyCompleter->popup()->viewport()->setMouseTracking(true);
    keyCompleter->popup()->viewport()->installEventFilter(this);
    connect(keyCompleter, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                justActivated = true;
                if (index.data(IsActiveRole).toBool())
                    Q_EMIT commandChosen(index.data(CommandListModel::CommandNameRole).toByteArray());
            });
}

void OmniSearchEdit::setupMembers()
{
    memberModel = new QStandardItemModel(this);
    memberFilter = new KeywordFilterModel(this);
    memberFilter->setSourceModel(memberModel);
    memberCompleter = new QCompleter(memberFilter, this);
    memberCompleter->setWidget(this);
    memberCompleter->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    makePopup(memberCompleter);
    memberCompleter->popup()->installEventFilter(this);
    connect(memberCompleter, qOverload<const QModelIndex&>(&QCompleter::highlighted),
            this, [this](const QModelIndex &index) {
                completeMember(index.data(Qt::EditRole).toString(), false);
            });
    connect(memberCompleter, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                QString name = index.data(Qt::EditRole).toString();
                completeMember(name, true);
                if (!name.endsWith(QLatin1Char('.')))
                    activateObject();
            });
}

/* "/error": "add a new type /error to filter on all objects marked as
 * recompute error", over every open document (docs/HandsOnQueue.md entry
 * 165). A keyword filter, as for commands and parameters, over a list made
 * when the mode is entered and once per showing of the box -- "I assume the
 * list is built per showing of the omni search. so no need to refresh the
 * list".
 */
void OmniSearchEdit::setupErrors()
{
    errorModel = new QStandardItemModel(this);
    errorFilter = new KeywordFilterModel(this);
    errorFilter->setSourceModel(errorModel);
    errorCompleter = new QCompleter(errorFilter, this);
    errorCompleter->setWidget(this);
    errorCompleter->setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    makePopup(errorCompleter);
    errorCompleter->popup()->installEventFilter(this);
    connect(errorCompleter, qOverload<const QModelIndex&>(&QCompleter::activated),
            this, [this](const QModelIndex &index) {
                // Return on the text it puts in: the Return that picked
                // the row must not be taken for a second one. Set after,
                // since the text put in clears the flag.
                if (activateErrorRow(index, false))
                    justActivated = true;
            });
}

void OmniSearchEdit::fillErrors()
{
    errorsStale = false;
    errorModel->clear();
    App::Document *ownerDoc = owner() ? owner()->getDocument() : nullptr;
    for (auto doc : App::GetApplication().getDocuments()) {
        for (auto obj : doc->getObjects()) {
            if (!obj || !obj->isAttachedToDocument() || !obj->isError())
                continue;
            const QString name = QString::fromUtf8(obj->getNameInDocument());
            const QString docName = QString::fromUtf8(doc->getName());
            const QString title = doc == ownerDoc ? name : docName + QLatin1Char('#') + name;
            const QString status = QString::fromUtf8(obj->getStatusString());
            // The <<label>> leads, as in the object completer's rows
            QString label;
            if (obj->Label.getStrValue() != obj->getNameInDocument())
                label = QString::fromUtf8(App::quote(obj->Label.getStrValue()).c_str());
            auto item = new QStandardItem(title);
            item->setData(title, TitleRole);
            item->setData(label.isEmpty() ? status : label + QStringLiteral("  ") + status,
                          DescriptionRole);
            item->setData(label.isEmpty() ? status : label + QLatin1Char('\n') + status,
                          Qt::ToolTipRole);
            item->setData(QStringList{name, label, docName,
                                      QString::fromUtf8(doc->Label.getValue()), status}
                              .join(QLatin1Char(' ')),
                          SearchTextRole);
            item->setData(docName, ErrorDocumentRole);
            item->setData(name, ErrorObjectRole);
            if (Application::Instance) {
                if (auto vp = Application::Instance->getViewProvider(obj))
                    item->setIcon(vp->getIcon());
            }
            errorModel->appendRow(item);
        }
    }
    if (errorModel->rowCount())
        return;
    // Said, rather than an empty list that looks like a box that failed;
    // no search text, so a keyword typed leaves it out
    auto item = new QStandardItem(tr("No object in error"));
    item->setData(item->text(), TitleRole);
    item->setData(tr("No open document has an object marked with a recompute error"),
                  DescriptionRole);
    item->setData(false, IsActiveRole);
    item->setData(QString(), SearchTextRole);
    errorModel->appendRow(item);
}

bool OmniSearchEdit::activateErrorRow(const QModelIndex &index, bool tab)
{
    auto doc = App::GetApplication().getDocument(
        index.data(ErrorDocumentRole).toString().toUtf8().constData());
    auto obj = doc ? doc->getObject(index.data(ErrorObjectRole).toString().toUtf8().constData())
                   : nullptr;
    if (!obj || !obj->isAttachedToDocument())
        return false;
    // A path is read against an owner; with none (no object anywhere when
    // the box opened) the object is its own
    if (!owner())
        setOwner(obj);

    // The object completer's <<label>> rule (docs/HandsOnQueue.md entry
    // 165) over what was typed after "/error ": a leading "<<" inserts the
    // label; without it the internal name, unless the typing is part of the
    // label alone -- "with << label wins, without internal name wins".
    const QString name = QString::fromUtf8(obj->getNameInDocument());
    const QString label = QString::fromUtf8(obj->Label.getValue());
    bool useLabel = false;
    if (label != name) {
        QString t = input.query.trimmed();
        const bool led = t.startsWith(QLatin1Char('<'));
        if (led) {
            t.remove(0, t.startsWith(QLatin1String("<<")) ? 2 : 1);
            if (t.endsWith(QLatin1String(">>")))
                t.chop(2);
        }
        useLabel = led
            || (!t.isEmpty() && label.contains(t, Qt::CaseInsensitive)
                && !name.contains(t, Qt::CaseInsensitive));
    }
    QString path = useLabel ? QString::fromUtf8(App::quote(obj->Label.getStrValue()).c_str())
                            : name;
    if (!owner() || doc != owner()->getDocument())
        path = QString::fromUtf8(doc->getName()) + QLatin1Char('#') + path;

    // Tab completes the name and stays in "/error " (entry 177, the reporter
    // 2026-10-19 12:09: Tab "will erase the /error prefix"), the list
    // narrowed to it; Return is the object chosen, which the objects mode
    // selects
    if (tab) {
        setInputText(QString::fromLatin1(modePrefix(Mode::Error)) + path);
        return true;
    }
    setInputText(QString::fromLatin1(modePrefix(Mode::Object)) + path);
    hidePopups();
    Q_EMIT enterPressed();
    return true;
}

void OmniSearchEdit::setOwner(App::DocumentObject *owner)
{
    if (owner && !owner->isAttachedToDocument())
        owner = nullptr;
    ownerObj = owner;
    // Each opening of the box starts here: the "/error" list is made
    // again the next time it is asked for (docs/HandsOnQueue.md entry 165)
    errorsStale = true;
    if (objCompleter) {
        objCompleter->setDocumentObject(owner);
        listCompleter->setDocumentObject(owner);
        return;
    }
    if (!owner)
        return;
    objCompleter = new ExpressionCompleter(owner, this, /*noProperty*/false, /*checkInList*/false);
    objCompleter->setLocalObjects(localObjects());
    // A second one for the chooser's list: completionsFor() moves the
    // completer's prefix and tokenizer, which the popup's must keep
    listCompleter = new ExpressionCompleter(owner, this, /*noProperty*/false, /*checkInList*/false);
    listCompleter->setLocalObjects(localObjects());
    objCompleter->setWidget(this);
    makePopup(objCompleter);
    objCompleter->popup()->installEventFilter(this);
    // Moving through the list only completes the text; picking a row (a
    // click here, Tab in the key handling) is what commits it.
    connect(objCompleter, qOverload<const QString&>(&QCompleter::highlighted),
            this, &OmniSearchEdit::completeObject);
    connect(objCompleter, qOverload<const QString&>(&QCompleter::activated),
            this, [this](const QString &completion) {
                completeObject(completion);
                activateObject();
            });
}

App::DocumentObject *OmniSearchEdit::owner() const
{
    return ownerObj.getObject();
}

void OmniSearchEdit::setLocalObjects(const std::vector<App::DocumentObject*> &objs)
{
    localObjs.clear();
    for (auto obj : objs) {
        if (obj && obj->isAttachedToDocument())
            localObjs.emplace_back(obj);
    }
    if (objCompleter) {
        objCompleter->setLocalObjects(objs);
        listCompleter->setLocalObjects(objs);
    }
}

std::vector<App::DocumentObject*> OmniSearchEdit::localObjects() const
{
    std::vector<App::DocumentObject*> objs;
    for (auto &t : localObjs) {
        if (auto obj = t.getObject())
            objs.push_back(obj);
    }
    return objs;
}

void OmniSearchEdit::setInputText(const QString &text)
{
    setText(text);
    setCursorPosition(text.size());
    onTextEdited(text);
}

// The chooser popup is a window of its own: shown before the box is the
// active window it is torn down by the activation that follows, so wait
// for the focus that activation brings.
void OmniSearchEdit::requestChooser()
{
    requestInput(QStringLiteral("/"));
}

// As the chooser: the text brings a popup up, which waits for the focus. The
// text itself is in the box at once -- but for the chooser's lone slash,
// which says nothing without its list and comes with it as it always did.
void OmniSearchEdit::requestInput(const QString &text)
{
    if (hasFocus()) {
        pendingInput.clear();
        setInputText(text);
        return;
    }
    pendingInput = text;
    if (text != QLatin1String("/")) {
        setText(text);
        setCursorPosition(text.size());
    }
}

void OmniSearchEdit::focusInEvent(QFocusEvent *event)
{
    QLineEdit::focusInEvent(event);
    if (!pendingInput.isEmpty()) {
        const QString text = pendingInput;
        pendingInput.clear();
        QTimer::singleShot(0, this, [this, text]() {
            if (isVisible() && hasFocus())
                setInputText(text);
        });
    }
}

QCompleter *OmniSearchEdit::activeCompleter() const
{
    switch (input.mode) {
    case Mode::Chooser:
        return chooser;
    case Mode::Object:
        if (memberCompleter->popup()->isVisible())
            return memberCompleter;
        return objCompleter;
    case Mode::Command:
        return cmdCompleter;
    case Mode::Param:
        return paramCompleter;
    case Mode::Key:
        return keyCompleter;
    case Mode::Error:
        return errorCompleter;
    }
    return nullptr;
}

bool OmniSearchEdit::popupVisible() const
{
    for (auto c : {chooser, static_cast<QCompleter*>(objCompleter), cmdCompleter, paramCompleter,
                   keyCompleter, memberCompleter, errorCompleter}) {
        if (c && c->popup()->isVisible())
            return true;
    }
    return false;
}

void OmniSearchEdit::hidePopups()
{
    for (auto c : {chooser, static_cast<QCompleter*>(objCompleter), cmdCompleter, paramCompleter,
                   keyCompleter, memberCompleter, errorCompleter}) {
        if (c)
            c->popup()->hide();
    }
}

QRect OmniSearchEdit::popupRect() const
{
    QRect r = rect();
    if (r.width() < 300)
        r.setWidth(300);
    return r;
}

int OmniSearchEdit::filteredRowCount() const
{
    switch (input.mode) {
    case Mode::Command:
        return cmdFilter->rowCount();
    case Mode::Param:
        return paramFilter->rowCount();
    case Mode::Key:
        return keyFilter->rowCount();
    case Mode::Error:
        return errorFilter->rowCount();
    default:
        return 0;
    }
}

QModelIndex OmniSearchEdit::filteredRow(int row) const
{
    switch (input.mode) {
    case Mode::Command:
        return cmdFilter->index(row, 0);
    case Mode::Param:
        return paramFilter->index(row, 0);
    case Mode::Key:
        return keyFilter->index(row, 0);
    case Mode::Error:
        return errorFilter->index(row, 0);
    default:
        return {};
    }
}

// The current row, which Return takes, is selected too: the completer makes it
// current alone, so nothing marked it, and an unfiltered one spent the first
// Down on selecting it. Not with `mark` false: a member is written into the
// line when its row is selected.
static void showListPopup(QCompleter *completer, const QRect &rect, bool mark = true)
{
    completer->complete(rect);
    auto popup = completer->popup();
    if (!popup->currentIndex().isValid() && completer->completionModel()->rowCount())
        popup->setCurrentIndex(completer->completionModel()->index(0, 0));
    const QModelIndex current = popup->currentIndex();
    if (mark && current.isValid() && !popup->selectionModel()->isSelected(current))
        popup->selectionModel()->select(current, QItemSelectionModel::ClearAndSelect);
}

void OmniSearchEdit::onTextEdited(const QString &text)
{
    if (completing)
        return;
    justActivated = false;
    Input parsed = parseInput(text);
    bool changed = parsed.mode != input.mode;
    input = parsed;
    if (changed) {
        hidePopups();
        Q_EMIT modeChanged(input.mode);
    }

    switch (input.mode) {
    case Mode::Chooser: {
        fillChooser();
        chooser->setCompletionPrefix(text);
        showListPopup(chooser, popupRect());
        auto popup = chooser->popup();
        // The recent items lead the list, and the box comes up on the
        // first of them: Return then carries out again what was confirmed
        // last. The completer by itself goes to the first row that begins
        // with what is typed -- the "/ " mode, under a recent command.
        const QModelIndex first = chooser->completionModel()->index(0, 0);
        if (first.data(ChooserRecentModeRole).isValid() && popup->currentIndex() != first) {
            popup->setCurrentIndex(first);
            popup->selectionModel()->select(first, QItemSelectionModel::ClearAndSelect);
        }
        break;
    }
    case Mode::Object:
        runObjectQuery();
        break;
    case Mode::Command:
        cmdModel->update();
        cmdFilter->setKeywords(input.query);
        if (cmdFilter->rowCount())
            showListPopup(cmdCompleter, popupRect());
        else
            cmdCompleter->popup()->hide();
        break;
    case Mode::Param:
        // A module adds its settings when it is loaded, which may be after
        // this box was made: without this they were never listed.
        paramModel->refresh();
        paramFilter->setKeywords(input.query);
        if (paramFilter->rowCount())
            showListPopup(paramCompleter, popupRect());
        else
            paramCompleter->popup()->hide();
        break;
    case Mode::Key:
        cmdModel->update();
        keyFilter->setKeywords(shortcutQuery(input.query));
        if (keyFilter->rowCount())
            showListPopup(keyCompleter, popupRect());
        else
            keyCompleter->popup()->hide();
        break;
    case Mode::Error:
        // Made on entering the mode and once per showing of the box, not
        // at each key stroke (docs/HandsOnQueue.md entry 165)
        if (changed || errorsStale)
            fillErrors();
        {
            // A name completed by Tab stays in this mode (entry 177) as the
            // objects mode writes it -- "Doc#Box", "<<My box>>": the marks
            // are no part of any row's words, so they part words here
            QString keys = input.query;
            for (QChar &c : keys) {
                if (c == QLatin1Char('#') || c == QLatin1Char('<') || c == QLatin1Char('>'))
                    c = QLatin1Char(' ');
            }
            errorFilter->setKeywords(keys);
        }
        if (errorFilter->rowCount())
            showListPopup(errorCompleter, popupRect());
        else
            errorCompleter->popup()->hide();
        break;
    }
}

// The '#' of "#Box": the expression completer only knows "Doc#Box", so
// it never sees that one
int OmniSearchEdit::objectSkip() const
{
    return input.query.startsWith(QLatin1Char('#'))
        && !input.query.startsWith(QLatin1String("#.")) ? 1 : 0;
}

void OmniSearchEdit::runObjectQuery()
{
    QString head, tail;
    if (splitMemberQuery(input.query, head, tail)) {
        if (objCompleter)
            objCompleter->popup()->hide();
        memberModel->clear();
        static QIcon docIcon(BitmapFactory().pixmap("Document"));
        for (auto &m : documentMembers(head, owner())) {
            auto item = new QStandardItem(m.name);
            item->setData(m.name, TitleRole);
            item->setData(m.description, DescriptionRole);
            item->setData(m.name, SearchTextRole);
            item->setIcon(m.name.endsWith(QLatin1Char('.'))
                    ? docIcon : CallTipsList::iconOfType(CallTip::Property));
            memberModel->appendRow(item);
        }
        memberFilter->setKeywords(tail);
        if (memberFilter->rowCount())
            showListPopup(memberCompleter, popupRect(), false);
        else
            memberCompleter->popup()->hide();
        resolveObjectQuery();
        return;
    }
    memberCompleter->popup()->hide();
    if (objCompleter) {
        int skip = objectSkip();
        objCompleter->slotUpdate(input.query.mid(skip), cursorPosition() - input.offset - skip);
        // The completer's lazy init() re-sets its popup, which moves its
        // own filter ahead of ours; ours must see Tab and Return first,
        // as ExpressionCompleter turns Tab into Down and swallows it.
        auto popup = objCompleter->popup();
        popup->removeEventFilter(this);
        popup->installEventFilter(this);
        if (input.query.endsWith(QLatin1Char('.')))
            correctTypedCase();
    }
    resolveObjectQuery();
}

// A dot typed, and the list of what the text before it has: the text has
// resolved, whatever the letters' case it was typed in -- "pocket023." lists
// Pocket023's properties. The text takes the names of what it resolved to
// (docs/HandsOnQueue.md entry 95: "should auto correct object name to the
// resolved object", at each step, and whenever the list is shown).
void OmniSearchEdit::correctTypedCase()
{
    if (!objCompleter || input.mode != Mode::Object || !objCompleter->popup()->isVisible())
        return;
    auto proxy = qobject_cast<QAbstractProxyModel*>(objCompleter->completionModel());
    if (!proxy || !proxy->rowCount())
        return;
    // Any row of the list: its path is that of what the text resolved to,
    // and its own name after the last dot
    // through QCompleter: the override is private in ExpressionCompleter
    const QCompleter *completer = objCompleter;
    QString resolved = completer->pathFromIndex(proxy->mapToSource(proxy->index(0, 0)));
    int dot = resolved.lastIndexOf(QLatin1Char('.'));
    if (dot <= 0)
        return;
    resolved.truncate(dot + 1);
    const QString typed = text();
    if (resolved.size() > typed.size() - input.offset - objectSkip()
            || !typed.endsWith(resolved, Qt::CaseInsensitive)
            || typed.endsWith(resolved, Qt::CaseSensitive))
        return;
    Base::StateLocker guard(completing);
    const QString full = typed.left(typed.size() - resolved.size()) + resolved;
    setText(full);
    setCursorPosition(full.size());
    input = parseInput(full);
}

void OmniSearchEdit::resolveObjectQuery()
{
    ObjectMatch match;
    auto locals = localObjects();
    if (owner() && resolveObject(input.query, owner(), match, &locals)) {
        resolvedProp = match.prop;
        resolvedObj = match.obj;
        Q_EMIT objectResolved(match);
    }
    else {
        resolvedProp = nullptr;
        resolvedObj = App::SubObjectT();
        Q_EMIT objectUnresolved();
    }
}

// The splice of ExpressionLineEdit::slotCompleteText(), offset by the
// mode prefix the completer never sees.
void OmniSearchEdit::completeObject(const QString &completion)
{
    if (!objCompleter || input.mode != Mode::Object)
        return;
    Base::StateLocker guard(completing);
    int start, end, offset;
    QString prefix(completion);
    objCompleter->getPrefixRange(prefix, start, end, offset);
    int skip = objectSkip();
    QString query = input.query.mid(skip);
    // For a property or child of the owner object the model completes to
    // the expression shorthand ".Name" (a member of "this" object). The
    // owner here is only the document's first object, so keep what was
    // typed in front of the dot: "Box.Len" -> "Box.Length", not ".Length".
    if (prefix.startsWith(QLatin1Char('.'))) {
        QString replaced = query.mid(start, end - start);
        int dot = replaced.lastIndexOf(QLatin1Char('.'));
        if (dot > 0)
            prefix = replaced.left(dot) + prefix;
    }
    QString before = query.left(start) + prefix;
    QString after = query.mid(end);
    QString full = text().left(input.offset + skip) + before + after;
    setText(full);
    setCursorPosition(input.offset + skip + before.length() + offset);
    objCompleter->updatePrefixEnd(before.length());
    input = parseInput(full);
    resolveObjectQuery();
}

// A row of the member popup: the text becomes head + name. With advance,
// a name ending in '.' ("View1.") opens the next level's popup.
void OmniSearchEdit::completeMember(const QString &name, bool advance)
{
    QString head, tail;
    if (input.mode != Mode::Object || !splitMemberQuery(input.query, head, tail))
        return;
    Base::StateLocker guard(completing);
    QString full = text().left(input.offset) + head + name;
    setText(full);
    setCursorPosition(full.size());
    input = parseInput(full);
    if (advance && name.endsWith(QLatin1Char('.'))) {
        // Not from inside the popup's own activation
        QTimer::singleShot(0, this, [this]() { runObjectQuery(); });
        return;
    }
    resolveObjectQuery();
}

void OmniSearchEdit::activateObject()
{
    ObjectMatch match;
    auto locals = localObjects();
    if (owner() && resolveObject(input.query, owner(), match, &locals))
        Q_EMIT objectActivated(match);
}

// Tab on a popup: take its current row (the first when none is), as a
// click on it would -- but for the focus: Tab completes what is being typed,
// and the typing goes on. A click or Return on a property hands the focus to
// the editor of its value (docs/HandsOnQueue.md entry 94).
bool OmniSearchEdit::chooseCurrentRow()
{
    Base::StateLocker tab(byTab);
    auto c = activeCompleter();
    if (!c || !c->popup()->isVisible())
        return false;
    auto popup = c->popup();
    QModelIndex index = popup->currentIndex();
    if (!index.isValid() && popup->model() && popup->model()->rowCount())
        index = popup->model()->index(0, 0);
    if (!index.isValid())
        return false;
    popup->hide();
    switch (input.mode) {
    case Mode::Chooser:
        activateChooserRow(index);
        break;
    case Mode::Object:
        if (c == memberCompleter) {
            QString name = index.data(Qt::EditRole).toString();
            completeMember(name, true);
            if (!name.endsWith(QLatin1Char('.')))
                activateObject();
        }
        else {
            // The row's path, as moving the highlight onto it splices it:
            // its match text carries both the name and the <<label>> of an
            // object (docs/HandsOnQueue.md entry 165). Through QCompleter:
            // the override is private in ExpressionCompleter.
            auto proxy = qobject_cast<QAbstractProxyModel*>(popup->model());
            const QCompleter *completer = objCompleter;
            completeObject(proxy ? completer->pathFromIndex(proxy->mapToSource(index))
                                 : index.data(objCompleter->completionRole()).toString());
            activateObject();
        }
        break;
    case Mode::Command:
    case Mode::Key:
        if (index.data(IsActiveRole).toBool())
            Q_EMIT commandChosen(index.data(CommandListModel::CommandNameRole).toByteArray());
        break;
    case Mode::Param:
        if (auto info = ParamListModel::infoOf(index))
            Q_EMIT paramChosen(info);
        break;
    case Mode::Error:
        activateErrorRow(index, true);
        break;
    }
    return true;
}

/* The pointer on the shortcut of a command's row, in any list of commands:
 * shown as a link under it, and a click there -- pressed and let go -- asks
 * for the editor. The row is not picked by that, so it is there on a greyed
 * one too.
 */
bool OmniSearchEdit::shortcutEvent(QAbstractItemView *popup, QEvent *event)
{
    auto delegate = static_cast<OmniItemDelegate*>(popup->itemDelegate());
    auto point = [&](const QModelIndex &row, const QPoint *pos) {
        // the row first: it is offered a shortcut for being pointed at
        const OmniItemDelegate::Pointer was = delegate->pointer;
        delegate->pointer.row = row;
        delegate->pointer.onShortcut =
            pos && row.isValid() && delegate->shortcutRect(popup, row).contains(*pos);
        if (was.row != delegate->pointer.row || was.onShortcut != delegate->pointer.onShortcut) {
            if (delegate->pointer.onShortcut)
                popup->viewport()->setCursor(Qt::PointingHandCursor);
            else
                popup->viewport()->unsetCursor();
            popup->viewport()->update();
        }
    };
    switch (event->type()) {
    case QEvent::Leave:
    case QEvent::Hide:
        point({}, nullptr);
        shortcutPressed = false;
        return false;
    case QEvent::MouseMove:
    case QEvent::MouseButtonPress:
    case QEvent::MouseButtonRelease: {
        auto me = static_cast<QMouseEvent*>(event);
        const QPoint pos = me->pos();
        const QModelIndex row = popup->indexAt(pos);
        const bool offered = delegate->pointer.row == row
            || popup->selectionModel()->isSelected(row);
        point(row, &pos);
        if (event->type() == QEvent::MouseMove || me->button() != Qt::LeftButton)
            return shortcutPressed;
        if (event->type() == QEvent::MouseButtonPress) {
            // A finger comes down on a row that offered nothing yet: that is
            // a tap on the row
            shortcutPressed = delegate->pointer.onShortcut
                && (offered || !row.data(ShortcutRole).toString().isEmpty());
            return shortcutPressed;
        }
        if (!shortcutPressed)
            return false;
        shortcutPressed = false;
        if (delegate->pointer.onShortcut)
            Q_EMIT shortcutClicked(OmniItemDelegate::command(row));
        return true;
    }
    case QEvent::ToolTip:
        if (!delegate->pointer.onShortcut)
            return false;
        QToolTip::showText(static_cast<QHelpEvent*>(event)->globalPos(),
                           tr("Click to change the shortcut"), popup->viewport(),
                           delegate->shortcutRect(popup, delegate->pointer.row));
        return true;
    default:
        return false;
    }
}

bool OmniSearchEdit::expandGroupAt(const QModelIndex &index)
{
    if (!index.isValid() || !index.data(IsGroupRole).toBool())
        return false;
    auto popup = activeCompleter()->popup();
    QRect r = popup->visualRect(index);
    QRect global(popup->viewport()->mapToGlobal(r.topLeft()), r.size());
    Q_EMIT groupExpandRequested(index.data(CommandListModel::CommandNameRole).toByteArray(), global);
    return true;
}

bool OmniSearchEdit::eventFilter(QObject *obj, QEvent *event)
{
    // Keys go to the popup while one is up, and the completers forward
    // them to the edit's event() -- past any filter on the edit -- so the
    // popups are filtered instead: Tab picks the current row, Shift+Tab
    // moves up in it.
    auto active = activeCompleter();
    if (active && obj == active->popup() && event->type() == QEvent::KeyPress) {
        auto ke = static_cast<QKeyEvent*>(event);
        if (ke->key() == Qt::Key_Tab && ke->modifiers() == Qt::NoModifier) {
            if (chooseCurrentRow())
                return true;
        }
        else if (ke->key() == Qt::Key_Backtab) {
            QKeyEvent up(QEvent::KeyPress, Qt::Key_Up, Qt::NoModifier);
            QApplication::sendEvent(active->popup(), &up);
            return true;
        }
    }
    // The lists of commands: the shortcut on a row is one to click, the arrow
    // of a group row expands it
    for (auto c : {cmdCompleter, keyCompleter, chooser}) {
        if (!c || (obj != c->popup()->viewport() && obj != c->popup()))
            continue;
        auto popup = c->popup();
        if (obj == popup->viewport()) {
            if (shortcutEvent(popup, event))
                return true;
            if (c != chooser && event->type() == QEvent::MouseButtonPress) {
                auto me = static_cast<QMouseEvent*>(event);
                QModelIndex index = popup->indexAt(me->pos());
                if (index.isValid() && OmniItemDelegate::isGroup(index)
                        && OmniItemDelegate::arrowHitRect(popup->visualRect(index)).contains(me->pos())) {
                    expandGroupAt(index);
                    return true;
                }
            }
        }
        else if (c != chooser && event->type() == QEvent::KeyPress) {
            auto ke = static_cast<QKeyEvent*>(event);
            if (ke->key() == Qt::Key_Right && ke->modifiers() == Qt::NoModifier) {
                if (expandGroupAt(popup->currentIndex()))
                    return true;
            }
        }
        break;
    }
    // The object popup: ExpressionCompleter swallows Return into the list
    // view, so the box never hears it; take it here.
    if (objCompleter && obj == objCompleter->popup() && event->type() == QEvent::KeyPress) {
        auto ke = static_cast<QKeyEvent*>(event);
        if ((ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter)
                && ke->modifiers() == Qt::NoModifier) {
            objCompleter->popup()->hide();
            Q_EMIT enterPressed();
            return true;
        }
    }
    return QLineEdit::eventFilter(obj, event);
}

void OmniSearchEdit::keyPressEvent(QKeyEvent *event)
{
    switch (event->key()) {
    case Qt::Key_Return:
    case Qt::Key_Enter:
        if (justActivated) {
            // The popup already answered this key with an activation
            justActivated = false;
            event->accept();
            return;
        }
        if (!popupVisible()) {
            Q_EMIT enterPressed();
            event->accept();
            return;
        }
        break;
    default:
        break;
    }
    QLineEdit::keyPressEvent(event);
}

void OmniSearchEdit::contextMenuEvent(QContextMenuEvent *event)
{
    QMenu *menu = createStandardContextMenu();
    if (objCompleter)
        objCompleter->setupContextMenu(menu);
    menu->exec(event->globalPos());
    delete menu;
}

// ---------------------------------------------------------------------------
// OmniSearchBox

OmniSearchBox *OmniSearchBox::instance()
{
    static QPointer<OmniSearchBox> inst;
    if (!inst)
        inst = new OmniSearchBox(getMainWindow());
    return inst;
}

OmniSearchBox::OmniSearchBox(QWidget *parent)
    : QFrame(parent, Qt::Tool | Qt::FramelessWindowHint)
{
    setObjectName(QStringLiteral("OmniSearchBox"));
    setFrameShape(QFrame::StyledPanel);
    setFrameShadow(QFrame::Raised);
    setAutoFillBackground(true);

    auto layout = new QVBoxLayout(this);
    layout->setContentsMargins(6, 6, 6, 6);
    lineEdit = new OmniSearchEdit(this);
    lineEdit->setObjectName(QStringLiteral("OmniSearchEdit"));
    layout->addWidget(lineEdit);

    panelHost = new QWidget(this);
    panelLayout = new QVBoxLayout(panelHost);
    panelLayout->setContentsMargins(0, 4, 0, 0);
    propertyPanel = new OmniPropertyPanel(panelHost);
    propertyPanel->setObjectName(QStringLiteral("OmniPropertyPanel"));
    paramPanel = new OmniParamPanel(panelHost);
    paramPanel->setObjectName(QStringLiteral("OmniParamPanel"));
    shortcutPanel = new OmniShortcutPanel(panelHost);
    shortcutPanel->setObjectName(QStringLiteral("OmniShortcutPanel"));
    panelLayout->addWidget(propertyPanel);
    panelLayout->addWidget(paramPanel);
    panelLayout->addWidget(shortcutPanel);
    propertyPanel->hide();
    paramPanel->hide();
    shortcutPanel->hide();
    panelHost->hide();
    layout->addWidget(panelHost);

    connect(lineEdit, &OmniSearchEdit::modeChanged, this, &OmniSearchBox::onModeChanged);
    connect(lineEdit, &OmniSearchEdit::objectResolved, this, &OmniSearchBox::onObjectResolved);
    connect(lineEdit, &OmniSearchEdit::objectUnresolved, this, &OmniSearchBox::onObjectUnresolved);
    connect(lineEdit, &OmniSearchEdit::objectActivated, this, &OmniSearchBox::onObjectActivated);
    connect(lineEdit, &OmniSearchEdit::commandChosen, this, &OmniSearchBox::onCommandChosen);
    connect(lineEdit, &OmniSearchEdit::groupExpandRequested, this, &OmniSearchBox::onGroupExpandRequested);
    connect(lineEdit, &OmniSearchEdit::paramChosen, this, &OmniSearchBox::onParamChosen);
    connect(lineEdit, &OmniSearchEdit::enterPressed, this, &OmniSearchBox::onEnterPressed);
    connect(propertyPanel, &OmniPropertyPanel::finished, this, &OmniSearchBox::dismiss);
    connect(paramPanel, &OmniParamPanel::finished, this, &OmniSearchBox::dismiss);
    connect(lineEdit, &OmniSearchEdit::shortcutClicked, this, &OmniSearchBox::onShortcutClicked);
    connect(shortcutPanel, &OmniShortcutPanel::finished, this, &OmniSearchBox::dismiss);
    connect(shortcutPanel, &OmniShortcutPanel::resized, this, [this]() {
        if (shortcutPanel->isVisible())
            adjustSize();
    });
}

OmniSearchBox::~OmniSearchBox()
{
    qApp->removeEventFilter(this);
}

TreeWidget *OmniSearchBox::tree() const
{
    if (launchTree)
        return launchTree;
    return TreeWidget::instance();
}

void OmniSearchBox::open()
{
    open(QString());
}

void OmniSearchBox::open(const QString &text, TreeWidget *from)
{
    // Open already, for another tree view: that one is done with its search
    if (launchTree != from) {
        if (auto t = tree())
            t->resetItemSearch();
    }
    launchTree = from;

    App::DocumentObject *owner = nullptr;
    if (auto t = tree())
        owner = t->startItemSearch();
    if (!owner) {
        if (auto doc = Application::Instance->activeDocument()) {
            const auto &objs = doc->getDocument()->getObjects();
            if (!objs.empty())
                owner = objs.front();
        }
    }
    // The selection is what a leading '.' refers to, and its first object
    // is the owner queries are parsed against; without one the owner is
    // only a parsing context and '.' names nothing.
    std::vector<App::DocumentObject*> selected;
    for (const auto &sel : Selection().getSelectionT("*", ResolveMode::NoResolve)) {
        auto obj = sel.getSubObject();
        if (obj && obj->isAttachedToDocument()
                && std::find(selected.begin(), selected.end(), obj) == selected.end())
            selected.push_back(obj);
    }
    if (!selected.empty())
        owner = selected.front();
    lineEdit->setOwner(owner);
    lineEdit->setLocalObjects(selected);

    hidePanels();
    lineEdit->hidePopups();
    place();
    show();
    raise();
    activateWindow();
    if (text.isEmpty())
        lineEdit->requestChooser();
    else
        lineEdit->requestInput(text);
    lineEdit->setFocus();
    qApp->removeEventFilter(this);
    qApp->installEventFilter(this);
}

void OmniSearchBox::dismiss()
{
    hide();
}

void OmniSearchBox::showEvent(QShowEvent *event)
{
    followTheme();
    QFrame::showEvent(event);
}

void OmniSearchBox::changeEvent(QEvent *event)
{
    QFrame::changeEvent(event);
    // A theme applied while the box exists: the main window is polished by
    // the new sheet in the same pass, not necessarily before this box, so
    // its ground is read once the pass is over.
    if ((event->type() == QEvent::StyleChange || event->type() == QEvent::PaletteChange)
            && !themeQueued) {
        themeQueued = true;
        QTimer::singleShot(0, this, [this]() {
            themeQueued = false;
            followTheme();
        });
    }
}

void OmniSearchBox::followTheme()
{
    auto mw = getMainWindow();
    if (!mw)
        return;
    // The main window's ground as the theme paints it: a style sheet's
    // background for QMainWindow is written into its palette when the
    // sheet polishes it, and without a sheet it is the application's.
    const QColor ground = mw->palette().color(mw->backgroundRole());
    if (palette().color(QPalette::Window) != ground) {
        QPalette pal = palette();
        pal.setColor(QPalette::Window, ground);
        setPalette(pal);  // a PaletteChange: queued above, and then equal
    }
    paramPanel->greyDefaultLine();
    shortcutPanel->greyQuietLines();
}

void OmniSearchBox::hideEvent(QHideEvent *event)
{
    qApp->removeEventFilter(this);
    lineEdit->hidePopups();
    hidePanels();
    if (auto t = tree())
        t->resetItemSearch();
    launchTree = nullptr;
    Selection().rmvPreselect();
    QFrame::hideEvent(event);
}

void OmniSearchBox::place()
{
    QWidget *anchor = getMainWindow();
    if (auto view = getMainWindow()->activeWindow())
        anchor = view;
    QRect g(anchor->mapToGlobal(QPoint(0, 0)), anchor->size());
    int w = std::clamp(int(g.width() * 0.6), 400, 720);
    // Fixed width: the panels below the edit only ever change the height
    setFixedWidth(w);
    adjustSize();
    move(g.center().x() - w / 2, g.top() + 40);
}

void OmniSearchBox::showPanel(QWidget *panel)
{
    for (auto p : {static_cast<QWidget*>(propertyPanel), static_cast<QWidget*>(paramPanel),
                   static_cast<QWidget*>(shortcutPanel)})
        p->setVisible(p == panel);
    panelHost->show();
    adjustSize();
}

void OmniSearchBox::hidePanels()
{
    propertyPanel->clear();
    paramPanel->clear();
    shortcutPanel->clearCommand();
    propertyPanel->hide();
    paramPanel->hide();
    shortcutPanel->hide();
    panelHost->hide();
    if (isVisible())
        adjustSize();
}

bool OmniSearchBox::eventFilter(QObject *obj, QEvent *event)
{
    if (event->type() == QEvent::MouseButtonPress && obj->isWidgetType() && isVisible()) {
        auto w = static_cast<QWidget*>(obj);
        if (w == this || isAncestorOf(w))
            return false;
        if (menuRunning || QApplication::activePopupWidget() || QApplication::activeModalWidget())
            return false;
        // A click into the main window while the box shows is a dismissal
        dismiss();
    }
    return false;
}

// Losing the activation to another window -- the main window on a click
// into it, another application -- is a dismissal, unless the window is one
// of ours: the expression dialog a bound property's editor opens is a
// child of the box, and a menu or completer popup takes no activation.
bool OmniSearchBox::event(QEvent *event)
{
    if (event->type() == QEvent::WindowDeactivate && isVisible()) {
        QTimer::singleShot(0, this, [this]() {
            if (!isVisible() || menuRunning || isActiveWindow())
                return;
            if (QApplication::activePopupWidget())
                return;
            if (auto active = QApplication::activeWindow()) {
                for (QWidget *w = active; w; w = w->parentWidget()) {
                    if (w == this)
                        return;
                }
            }
            dismiss();
        });
    }
    return QFrame::event(event);
}

// Esc with a popup up closes the popup (the completer takes it before the
// edit); Esc here means there was none, and closes the box.
void OmniSearchBox::keyPressEvent(QKeyEvent *event)
{
    if (event->key() == Qt::Key_Escape) {
        dismiss();
        event->accept();
        return;
    }
    QFrame::keyPressEvent(event);
}

void OmniSearchBox::onModeChanged(Mode mode)
{
    hidePanels();
    if (mode != Mode::Object) {
        if (auto t = tree())
            t->resetItemSearch();
        Selection().rmvPreselect();
    }
}

// The text names something: show it in the tree. The property editor waits
// for the row to be picked (onObjectActivated) or for Enter -- not for a
// keystroke or the highlight moving through the popup.
void OmniSearchBox::onObjectResolved(const ObjectMatch &match)
{
    auto t = tree();
    // A ".Name" query is about the selection, which the tree shows already.
    // So is the lone "." the property view's Ctrl+F types for several
    // selected objects: looked up in the tree it named the first of them,
    // and with the tree's "sync view" on that one was selected in place of
    // them all (docs/HandsOnQueue.md entry 78).
    const bool local = lineEdit->currentInput().query.trimmed().startsWith(QLatin1Char('.'));
    if (match.prop) {
        if (panelHost->isVisible() && !propertyPanel->isFor(match.prop))
            hidePanels();
        if (local)
            return;
        if (t)
            t->resetItemSearch();
        auto obj = match.obj.getObject();
        if (!obj)  // a document's or its view's member: nothing in the tree
            return;
        if (t) {
            if (auto item = TreeWidget::selectUp(match.obj, nullptr, false))
                t->scrollToItem(item);
        }
        {
            SelectionNoTopParentCheck guard;
            Selection().setPreselect(obj->getDocument()->getName(), obj->getNameInDocument(),
                                     match.obj.getSubName().c_str(), 0, 0, 0,
                                     SelectionChanges::MsgSource::TreeView);
        }
        return;
    }
    if (panelHost->isVisible())
        hidePanels();
    if (t && !local)
        t->itemSearch(lineEdit->currentInput().query, false);
}

void OmniSearchBox::onObjectActivated(const ObjectMatch &match)
{
    if (!match.prop)
        return;
    // Completed by Tab, the text is not confirmed yet and the typing goes on
    // in the box: the property's editor is shown and does not take the focus
    // (docs/HandsOnQueue.md entry 94). Return hands it over.
    const bool typing = lineEdit->completingByTab();
    if (!typing)
        addRecentItem(Mode::Object, lineEdit->text());
    if (!propertyPanel->isFor(match.prop)) {
        propertyPanel->setProperty(match.prop, match.obj, match.props);
        showPanel(propertyPanel);
    }
    if (typing)
        lineEdit->setFocus();
    else
        propertyPanel->focusEditor();
}

void OmniSearchBox::onObjectUnresolved()
{
    if (panelHost->isVisible())
        hidePanels();
    if (auto t = tree())
        t->resetItemSearch();
}

void OmniSearchBox::selectObject(const ObjectMatch &match)
{
    addRecentItem(Mode::Object, lineEdit->text());
    if (auto t = tree())
        t->itemSearch(lineEdit->currentInput().query, true);
    lineEdit->hidePopups();
    QPoint pt = lineEdit->mapToGlobal(QPoint(0, lineEdit->height()));
    {
        Base::StateLocker guard(menuRunning);
        SelectionContext selctx;
        SelUpMenu menu(this);
        TreeWidget::populateSelUpMenu(&menu, &match.obj);
        if (menu.actions().isEmpty())
            menu.addAction(tr("<None>"))->setEnabled(false);
        TreeWidget::execSelUpMenu(&menu, pt);
    }
    dismiss();
}

void OmniSearchBox::onCommandChosen(const QByteArray &name)
{
    dismiss();
    auto &manager = Application::Instance->commandManager();
    if (name.size()) {
        addRecentItem(Mode::Command, QString::fromLatin1(name));
        manager.runCommandByName(name.constData());
        CmdHistoryAction::onInvokeCommand(name.constData(), true);
    }
}

void OmniSearchBox::onGroupExpandRequested(const QByteArray &name, const QRect &rect)
{
    auto cmd = Application::Instance->commandManager().getCommandByName(name.constData());
    if (!cmd)
        return;
    cmd->initAction();
    auto group = qobject_cast<ActionGroup*>(cmd->getAction());
    if (!group)
        return;
    lineEdit->hidePopups();
    {
        Base::StateLocker guard(menuRunning);
        QMenu menu(this);
        group->populateMenu(&menu);
        setupMenuStyle(&menu);
        menu.exec(QPoint(rect.right(), rect.top()));
    }
    dismiss();
}

void OmniSearchBox::onParamChosen(const ParamInfo *info)
{
    if (info)
        addRecentItem(Mode::Param, QString::fromUtf8(info->fullPath().c_str()));
    lineEdit->hidePopups();
    paramPanel->setParam(info);
    showPanel(paramPanel);
    paramPanel->focusEditor();
}

void OmniSearchBox::onShortcutClicked(const QByteArray &name)
{
    lineEdit->hidePopups();
    shortcutPanel->setCommand(name);
    showPanel(shortcutPanel);
    shortcutPanel->focusEditor();
}

void OmniSearchBox::onEnterPressed()
{
    switch (lineEdit->mode()) {
    case Mode::Chooser:
        break;
    case Mode::Object: {
        ObjectMatch match;
        auto locals = lineEdit->localObjects();
        if (!lineEdit->owner()
                || !resolveObject(lineEdit->currentInput().query, lineEdit->owner(), match, &locals))
            break;
        if (match.prop)
            onObjectActivated(match);
        else
            selectObject(match);
        break;
    }
    case Mode::Command:
    case Mode::Key:
        if (lineEdit->filteredRowCount() == 1) {
            auto index = lineEdit->filteredRow(0);
            if (index.data(IsActiveRole).toBool())
                onCommandChosen(index.data(CommandListModel::CommandNameRole).toByteArray());
        }
        break;
    case Mode::Param:
        if (lineEdit->filteredRowCount() == 1)
            onParamChosen(ParamListModel::infoOf(lineEdit->filteredRow(0)));
        break;
    case Mode::Error:
        if (lineEdit->filteredRowCount() == 1)
            lineEdit->activateErrorRow(lineEdit->filteredRow(0), false);
        break;
    }
}

#include "OmniSearchBox.moc"
#include "moc_OmniSearchBox.cpp"
