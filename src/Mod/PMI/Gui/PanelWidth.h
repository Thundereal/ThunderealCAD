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

#include <QAbstractItemView>
#include <QAbstractSpinBox>
#include <QComboBox>
#include <QFormLayout>
#include <QLabel>
#include <QSignalBlocker>
#include <QStyle>
#include <QStyleOptionComboBox>
#include <QStylePainter>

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
