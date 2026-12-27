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

#ifndef PMIGUI_PANELWIDTH_H
#define PMIGUI_PANELWIDTH_H

#include <algorithm>
#include <vector>

#include <QAbstractItemView>
#include <QAbstractSpinBox>
#include <QComboBox>
#include <QEvent>
#include <QFormLayout>
#include <QIcon>
#include <QLabel>
#include <QListWidget>
#include <QPainter>
#include <QPixmap>
#include <QPushButton>
#include <QSignalBlocker>
#include <QStyle>
#include <QStyleOptionButton>
#include <QStyleOptionComboBox>
#include <QStyledItemDelegate>
#include <QStylePainter>
#include <QToolButton>

/** An annotation's panel is narrow (register 1115): it lives in a dock the
 * user keeps slim, and a panel that asks for more pushes the 3D view aside.
 *
 * Two things keep it so. The texts are short, their full words in the
 * tooltips -- of the field and of its label alike. And what can cut its
 * text gives way: a field asks for the room of an ordinary value and not of
 * the longest its range, or a translated word, could bring; a combo box for
 * a few letters, with what is chosen said whole in its tooltip and the open
 * list as wide as its longest entry. tests/gui/pmi-panel-width.py holds each
 * kind's panel under a number, so a text that grows shows itself.
 */
namespace PMIGui::PanelWidth
{

/// A number's field: the room of an ordinary value
inline void giveWay(QAbstractSpinBox* box)
{
    const QFontMetrics fm = box->fontMetrics();
    box->setMinimumWidth(fm.horizontalAdvance(QStringLiteral("-00.000 mm")) + 2 * fm.height());
}

/// The open list of a combo box as wide as its longest entry: called once
/// its entries are in
inline void fitList(QComboBox* box)
{
    auto view = box->view();
    const int scroll = box->style()->pixelMetric(QStyle::PM_ScrollBarExtent, nullptr, box);
    view->setMinimumWidth(view->sizeHintForColumn(0) + scroll + 2 * view->frameWidth());
    view->setTextElideMode(Qt::ElideNone);
}

/// What is chosen in a combo box, whole, as its tooltip after \a what, the
/// row's name. An entry's own tooltip is its full words
inline void say(QComboBox* box, const QString& what)
{
    QString chosen = box->itemData(box->currentIndex(), Qt::ToolTipRole).toString();
    if (chosen.isEmpty()) {
        chosen = box->currentText();
    }
    box->setToolTip(chosen.isEmpty() ? what : QStringLiteral("%1: %2").arg(what, chosen));
}

/// A combo box: the room of so many letters; what is chosen is cut where it
/// is longer, and said whole in the tooltip
inline void giveWay(QComboBox* box, const QString& what, int letters = 6)
{
    box->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
    box->setMinimumContentsLength(letters);
    QObject::connect(box, &QComboBox::currentTextChanged, box, [box, what]() { say(box, what); });
    say(box, what);
}

/** A combo box that ends what it cuts with an ellipsis. Qt's own cuts it in
 * the middle of a letter, which reads as a whole short word.
 */
class ElideComboBox: public QComboBox
{
public:
    using QComboBox::QComboBox;

    /// An entry of short \a text whose \a full words are in the tooltips
    void add(const QString& text, const QString& full, const QVariant& data = QVariant())
    {
        // In one step: the first entry is chosen as it comes in, and the
        // box says it at once
        const QSignalBlocker quiet(this);
        addItem(text, data);
        setItemData(count() - 1, full, Qt::ToolTipRole);
    }

protected:
    void paintEvent(QPaintEvent*) override
    {
        QStylePainter painter(this);
        QStyleOptionComboBox opt;
        initStyleOption(&opt);
        painter.drawComplexControl(QStyle::CC_ComboBox, opt);
        if (currentIndex() < 0) {
            opt.currentText = placeholderText();
        }
        const int room =
            style()->subControlRect(QStyle::CC_ComboBox, &opt, QStyle::SC_ComboBoxEditField, this)
                .width();
        opt.currentText = opt.fontMetrics.elidedText(opt.currentText, Qt::ElideRight, room - 4);
        painter.drawControl(QStyle::CE_ComboBoxLabel, opt);
    }
};

/** A name with a button beside it. The name says more than the button does, so
 * the button gives way first: its word is there while the name is whole beside
 * it, and its icon alone when it is not (register 1238). A layout took it the
 * other way round, the button's text for its least width, and the name was cut.
 * Laid out by hand: the least width is the icon's, whichever the button shows.
 */
class NameAndButton: public QWidget
{
public:
    NameAndButton(QLabel* name, QPushButton* button, const QIcon& icon, QWidget* parent)
        : QWidget(parent)
        , name(name)
        , button(button)
        , icon(icon)
        , word(button->text())
    {
        name->setParent(this);
        button->setParent(this);
        button->setAccessibleName(word);
        setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Fixed);
    }

    /// One more, small and as wide as it is, at the end of the row
    void add(QToolButton* small)
    {
        small->setParent(this);
        more.push_back(small);
    }

    QSize sizeHint() const override
    {
        return {nameWidth() + besideName(true), rowHeight()};
    }

    QSize minimumSizeHint() const override
    {
        return {name->minimumSizeHint().width() + besideName(false), rowHeight()};
    }

protected:
    void resizeEvent(QResizeEvent* event) override
    {
        QWidget::resizeEvent(event);
        place();
    }

    void showEvent(QShowEvent* event) override
    {
        QWidget::showEvent(event);
        place();
    }

    bool event(QEvent* event) override
    {
        // The name, or what the button and the small one look like, changed
        if (event->type() == QEvent::LayoutRequest) {
            updateGeometry();
            place();
        }
        else if (event->type() == QEvent::PaletteChange || event->type() == QEvent::StyleChange) {
            place();
        }
        return QWidget::event(event);
    }

private:
    int spacing() const
    {
        const int space = style()->pixelMetric(QStyle::PM_LayoutHorizontalSpacing, nullptr, this);
        return space >= 0 ? space : 6;
    }

    int rowHeight() const
    {
        int most = std::max(name->sizeHint().height(), button->sizeHint().height());
        for (auto small : more) {
            most = std::max(most, small->sizeHint().height());
        }
        return most;
    }

    /// The whole name, with what ElideLabel keeps free on either side of it
    int nameWidth() const
    {
        constexpr int padding = 4;
        return name->fontMetrics().horizontalAdvance(name->text()) + 2 * padding;
    }

    int buttonWidth(bool withWord) const
    {
        if (!withWord) {
            // As high as it is wide, whatever a style puts around a text
            return std::max(button->sizeHint().height(), button->iconSize().width() + 8);
        }
        // As QPushButton::sizeHint() asks, for a text it may not have now
        button->ensurePolished();
        QStyleOptionButton opt;
        opt.initFrom(button);
        opt.text = word;
        const QSize text = button->fontMetrics().size(Qt::TextShowMnemonic, word);
        return button->style()->sizeFromContents(QStyle::CT_PushButton, &opt, text, button).width();
    }

    int besideName(bool withWord) const
    {
        int width = buttonWidth(withWord) + spacing();
        for (auto small : more) {
            if (!small->isHidden()) {
                width += small->sizeHint().width() + spacing();
            }
        }
        return width;
    }

    /** The icon in the colour the word has: the icons are drawn for a dark
     * ground or a light one, and a white arrow on a light button looked as if
     * the button were off.
     */
    void showIcon(bool on)
    {
        const QColor colour = on ? button->palette().color(QPalette::ButtonText) : QColor();
        if (colour == iconColour && on != button->icon().isNull()) {
            return;
        }
        iconColour = colour;
        if (!on) {
            button->setIcon(QIcon());
            return;
        }
        QPixmap map = icon.pixmap(button->iconSize(), button->devicePixelRatio());
        QPainter painter(&map);
        painter.setCompositionMode(QPainter::CompositionMode_SourceIn);
        painter.fillRect(QRectF(QPointF(), map.deviceIndependentSize()), colour);
        painter.end();
        button->setIcon(QIcon(map));
    }

    void place()
    {
        const bool withWord = nameWidth() + besideName(true) <= width();
        if (withWord == button->text().isEmpty()) {
            button->setText(withWord ? word : QString());
        }
        showIcon(!withWord);
        int right = width();
        auto put = [this, &right](QWidget* w, int wide) {
            const QRect at(right - wide, 0, wide, height());
            w->setGeometry(QStyle::visualRect(layoutDirection(), rect(), at));
            right -= wide + spacing();
        };
        for (auto it = more.rbegin(); it != more.rend(); ++it) {
            if (!(*it)->isHidden()) {
                put(*it, (*it)->sizeHint().width());
            }
        }
        // A theme's sheet may have a least width for every button, for a word
        button->setMinimumWidth(buttonWidth(false));
        put(button, buttonWidth(withWord));
        put(name, std::max(right, 0));
    }

    QLabel* name;
    QPushButton* button;
    QIcon icon;
    QString word;
    QColor iconColour;
    std::vector<QToolButton*> more;
};

/** A list as wide as its panel leaves it, its lines never wider: what is longer
 * ends with an ellipsis. A list lays its lines out once, as wide as it is then,
 * and made narrower kept that width and a scroll bar for it, which lay over the
 * second of two lines (register 1245).
 */
inline void giveWay(QListWidget* list)
{
    class NoWidth: public QStyledItemDelegate
    {
    public:
        using QStyledItemDelegate::QStyledItemDelegate;
        QSize sizeHint(const QStyleOptionViewItem& option, const QModelIndex& index) const override
        {
            return {0, QStyledItemDelegate::sizeHint(option, index).height()};
        }
    };
    list->setItemDelegate(new NoWidth(list));
    list->setTextElideMode(Qt::ElideRight);
    list->setResizeMode(QListView::Adjust);
    list->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
}

/// The full words of a short text, on a field and on its row's label
inline void fullWords(QFormLayout* form, QWidget* field, const QString& words)
{
    field->setToolTip(words);
    if (form) {
        if (auto label = form->labelForField(field)) {
            label->setToolTip(words);
        }
    }
}

}  // namespace PMIGui::PanelWidth

#endif  // PMIGUI_PANELWIDTH_H
