/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei <realthunder.dev@gmail.com>             *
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
# include <QAbstractButton>
# include <QAbstractScrollArea>
# include <QAbstractSpinBox>
# include <QCheckBox>
# include <QComboBox>
# include <QHelpEvent>
# include <QLabel>
# include <QLayout>
# include <QLineEdit>
# include <QPushButton>
# include <QRadioButton>
# include <QScrollArea>
# include <QStyleOptionButton>
# include <QStyleOptionComboBox>
# include <QStyleOptionFrame>
# include <QStyleOptionSpinBox>
# include <QStylePainter>
# include <QTimer>
# include <QToolTip>
#endif

#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/ElideCheckBox.h>
#include <Gui/ElideLabel.h>

#include "TaskTextFit.h"

FC_LOG_LEVEL_INIT("TaskView", true, true)

using namespace Gui::TaskView;

namespace
{

/// fitTaskWidgets()'s few letters
constexpr const char* FewKey = "fitMinWidth";
/// The least width a number field has from here, that of its value
constexpr const char* NumberKey = "taskNumberWidth";
/// ElideLabel keeps this much free on either side of its text
constexpr int ElideLabelPadding = 4;

QString plainText(QString text)
{
    // "&&" is a "&", a single one the mark of the next letter
    text.replace(QLatin1String("&&"), QString(QChar(1)));
    text.remove(QLatin1Char('&'));
    text.replace(QChar(1), QLatin1Char('&'));
    return text;
}

/// The label's text as one line of plain text, or none
QString labelText(const QLabel* label)
{
    if (label->wordWrap() || label->text().contains(QLatin1Char('\n'))
        || label->textFormat() == Qt::RichText
        || (label->textFormat() == Qt::AutoText && Qt::mightBeRichText(label->text()))) {
        return {};
    }
    return label->buddy() ? plainText(label->text()) : label->text();
}

/// What the widget's own initStyleOption(), which is protected, would say
QStyleOptionButton optionOf(const QAbstractButton* button)
{
    QStyleOptionButton opt;
    opt.initFrom(button);
    opt.text = button->text();
    opt.icon = button->icon();
    opt.iconSize = button->iconSize();
    if (button->isDown()) {
        opt.state |= QStyle::State_Sunken;
    }
    if (auto push = qobject_cast<const QPushButton*>(button)) {
        if (push->isFlat()) {
            opt.features |= QStyleOptionButton::Flat;
        }
        if (push->menu()) {
            opt.features |= QStyleOptionButton::HasMenu;
        }
        if (push->autoDefault() || push->isDefault()) {
            opt.features |= QStyleOptionButton::AutoDefaultButton;
        }
        if (push->isDefault()) {
            opt.features |= QStyleOptionButton::DefaultButton;
        }
        if (push->isChecked()) {
            opt.state |= QStyle::State_On;
        }
        if (!push->isFlat() && !push->isDown()) {
            opt.state |= QStyle::State_Raised;
        }
        return opt;
    }
    auto box = qobject_cast<const QCheckBox*>(button);
    if (box && box->checkState() == Qt::PartiallyChecked) {
        opt.state |= QStyle::State_NoChange;
    }
    else {
        opt.state |= button->isChecked() ? QStyle::State_On : QStyle::State_Off;
    }
    return opt;
}

QStyle::SubElement contentsOf(const QAbstractButton* button)
{
    if (qobject_cast<const QCheckBox*>(button)) {
        return QStyle::SE_CheckBoxContents;
    }
    if (qobject_cast<const QRadioButton*>(button)) {
        return QStyle::SE_RadioButtonContents;
    }
    return QStyle::SE_PushButtonContents;
}

/// The buttons whose text is looked after: not a tool button, whose style
/// shortens it already
bool isTextButton(const QAbstractButton* button)
{
    return button
        && (qobject_cast<const QCheckBox*>(button) || qobject_cast<const QRadioButton*>(button)
            || qobject_cast<const QPushButton*>(button));
}

int iconRoom(const QAbstractButton* button)
{
    // the 4 px a style puts between an icon and the text
    return button->icon().isNull() ? 0 : button->iconSize().width() + 4;
}

/** A widget's layout and every layout in it told to ask again.
 *
 * updateGeometry() tells the outermost one only; the rows inside it kept what
 * their widgets asked before, until the next layout pass, and the panel read
 * the same least width with either set of widths.
 */
void askAgain(QLayout* layout)
{
    for (int i = 0; i < layout->count(); ++i) {
        if (QLayout* inner = layout->itemAt(i)->layout()) {
            askAgain(inner);
        }
    }
    layout->invalidate();
}

/// The edit a number field shows its value in
QLineEdit* editOf(const QAbstractSpinBox* box)
{
    return box->findChild<QLineEdit*>(QString(), Qt::FindDirectChildrenOnly);
}

/** What a number field needs beside its value: the frame and the arrows, the
 * line edit's own margins, the cursor, and what stands in the edit at its
 * right end (the mark of an expression, ExpressionBinding).
 */
int aroundNumber(const QAbstractSpinBox* box, const QLineEdit* edit)
{
    // Asked at a width of its own, as a button's: the field may be narrower
    // than its frame and its arrows now
    constexpr int wide = 1000;
    QStyleOptionSpinBox opt;
    opt.initFrom(box);
    opt.rect = QRect(0, 0, wide, std::max(box->height(), 1));
    opt.subControls = QStyle::SC_SpinBoxFrame | QStyle::SC_SpinBoxEditField;
    opt.buttonSymbols = box->buttonSymbols();
    if (opt.buttonSymbols != QAbstractSpinBox::NoButtons) {
        opt.subControls |= QStyle::SC_SpinBoxUp | QStyle::SC_SpinBoxDown;
    }
    opt.frame = box->hasFrame();
    const QStyle* style = box->style();
    const int inBox =
        style->subControlRect(QStyle::CC_SpinBox, &opt, QStyle::SC_SpinBoxEditField, box).width();
    QStyleOptionFrame frame;
    frame.initFrom(edit);
    frame.rect = QRect(0, 0, wide, std::max(edit->height(), 1));
    frame.lineWidth = edit->hasFrame()
        ? edit->style()->pixelMetric(QStyle::PM_DefaultFrameWidth, &frame, edit)
        : 0;
    frame.midLineWidth = 0;
    frame.state |= QStyle::State_Sunken;
    const int inEdit =
        edit->style()->subElementRect(QStyle::SE_LineEditContents, &frame, edit).width();
    const QMargins margins = edit->textMargins();
    // QLineEdit keeps 2 px free on either side of its text, and room for the
    // cursor behind it
    constexpr int own = 2 * 2;
    int around = (wide - inBox) + (wide - inEdit) + margins.left() + margins.right() + own
        + std::max(edit->style()->pixelMetric(QStyle::PM_TextCursorWidth, &frame, edit), 1) + 1;
    for (auto mark : edit->findChildren<QLabel*>(QString(), Qt::FindDirectChildrenOnly)) {
        if (mark->isVisibleTo(edit)) {
            around += mark->width();
        }
    }
    return around;
}

/** The width a combo box needs to show `text` px of text: as its size hint has
 * it, or by the place the style leaves the text, whichever is more. A style
 * sheet's size has no room for its arrow in it (Dark: 13 px short).
 */
int widthOfChoice(const QComboBox* box, int text)
{
    constexpr int wide = 1000;
    QStyleOptionComboBox opt;
    opt.initFrom(box);
    opt.editable = box->isEditable();
    opt.frame = box->hasFrame();
    opt.currentText = box->currentText();
    opt.iconSize = box->iconSize();
    opt.currentIcon = box->itemIcon(box->currentIndex());
    if (!opt.currentIcon.isNull()) {
        text += opt.iconSize.width() + 4;
    }
    const QStyle* style = box->style();
    const QSize shown(text, box->height());
    const int hint = style->sizeFromContents(QStyle::CT_ComboBox, &opt, shown, box).width();
    opt.rect = QRect(0, 0, wide, std::max(box->height(), 1));
    const int place =
        style->subControlRect(QStyle::CC_ComboBox, &opt, QStyle::SC_ComboBoxEditField, box).width();
    // the label is drawn a pixel in from either side of its place
    return std::max(hint, text + (wide - place) + 2);
}

/// The room the widget has for its text and the text's own width
struct Room
{
    int has = 0;
    int takes = 0;
};

Room textRoom(const QWidget* widget)
{
    const QFontMetrics fm(widget->font());
    if (auto label = qobject_cast<const QLabel*>(widget)) {
        const QString text = labelText(label);
        if (text.isEmpty()) {
            return {};
        }
        int has = label->contentsRect().width() - 2 * label->margin();
        if (qobject_cast<const Gui::ElideLabel*>(widget)) {
            has -= 2 * ElideLabelPadding;
        }
        return {has, fm.horizontalAdvance(text)};
    }
    if (auto box = qobject_cast<const QComboBox*>(widget)) {
        const int takes = fm.horizontalAdvance(box->currentText());
        return {box->width() - (widthOfChoice(box, takes) - takes), takes};
    }
    if (auto box = qobject_cast<const QAbstractSpinBox*>(widget)) {
        const QLineEdit* edit = editOf(box);
        if (!edit || edit->text().isEmpty()) {
            return {};
        }
        return {box->width() - aroundNumber(box, edit),
                QFontMetrics(edit->font()).horizontalAdvance(edit->text())};
    }
    auto button = qobject_cast<const QAbstractButton*>(widget);
    if (!isTextButton(button) || button->text().isEmpty()) {
        return {};
    }
    const QStyleOptionButton opt = optionOf(button);
    const QRect contents = widget->style()->subElementRect(contentsOf(button), &opt, widget);
    return {contents.width() - iconRoom(button), fm.horizontalAdvance(plainText(button->text()))};
}

}  // namespace

TaskTextFit::TaskTextFit(QWidget* panel, QScrollArea* area)
    : QObject(area)
    , panel(panel)
    , area(area)
    , timer(new QTimer(this))
{
    timer->setSingleShot(true);
    timer->setInterval(0);
    connect(timer, &QTimer::timeout, this, &TaskTextFit::check);
    panel->installEventFilter(this);
    area->viewport()->installEventFilter(this);
}

int TaskTextFit::wholeTextWidth(const QWidget* widget)
{
    const Room room = textRoom(widget);
    if (room.takes <= 0) {
        return 0;
    }
    // never less than Qt would have it; an Elide widget's own is the short one
    if (auto label = qobject_cast<const QLabel*>(widget)) {
        return std::max(room.takes + label->width() - room.has,
                        label->minimumSizeHint().width());
    }
    if (qobject_cast<const QAbstractSpinBox*>(widget) || qobject_cast<const QComboBox*>(widget)) {
        return room.takes + widget->width() - room.has;
    }
    auto button = qobject_cast<const QAbstractButton*>(widget);
    QStyleOptionButton opt = optionOf(button);
    // What the style puts round the text, asked at a width of its own: the
    // button may be narrower than its frame now
    opt.rect = QRect(0, 0, 1000, std::max(widget->height(), 1));
    const int around =
        opt.rect.width() - widget->style()->subElementRect(contentsOf(button), &opt, widget).width();
    const int whole = room.takes + around + iconRoom(button);
    // but a push button's, which is a width of the style's for any text
    return qobject_cast<const QPushButton*>(widget)
        ? whole
        : std::max(whole, widget->minimumSizeHint().width());
}

// A form's own minimum width below what its layout needs (register 854): a
// .ui's minimumSize stands in for the form's least width in the layout above
// it, so the panel read 250 for the Welding Symbol form, whose layout needs
// 297 in the Classic look on Linux and 274 on Windows, and the dock left the
// form squeezed below that -- every check box cut ("Field Welc"). 19 task
// forms set such a floor. Raised to the layout's need, deepest first, so a
// form inside a form is read raised; the form's own floor stays the lower
// bound, kept aside, since the need changes with the look. Nothing inside a
// scroll area of the page's own content: what scrolls there may be wider than
// its view.
void TaskTextFit::raiseFormFloors(QWidget* panel)
{
    constexpr const char *floorKey = "taskFormFloor";
    const QList<QWidget*> all = panel->findChildren<QWidget*>();
    // findChildren() lists a widget before its own children
    for (auto it = all.crbegin(); it != all.crend(); ++it) {
        QWidget *w = *it;
        QLayout *l = w->layout();
        if (!l)
            continue;
        QVariant floor = w->property(floorKey);
        if (!floor.isValid()) {
            // a widget with a layout and no minimum of its own has 0 here:
            // its least width is its layout's already
            if (w->minimumWidth() <= 0)
                continue;
            bool scrolled = false;
            for (QWidget *p = w->parentWidget(); p && p != panel; p = p->parentWidget()) {
                if (qobject_cast<QAbstractScrollArea*>(p)) {
                    scrolled = true;
                    break;
                }
            }
            if (scrolled)
                continue;
            floor = w->minimumWidth();
            w->setProperty(floorKey, floor);
        }
        const int least = std::max(floor.toInt(), l->totalMinimumSize().width());
        if (least != w->minimumWidth())
            w->setMinimumWidth(least);
    }
}

void TaskTextFit::refresh() const
{
    // Each level told, from the texts up to the panel: a widget says what it
    // asks, and the layout it stands in asks it again
    for (const Text& text : texts) {
        for (QWidget* w = text.widget; w && w != panel; w = w->parentWidget()) {
            if (QLayout* layout = w->layout()) {
                askAgain(layout);
            }
            w->updateGeometry();
        }
    }
    if (QLayout* layout = panel->layout()) {
        askAgain(layout);
    }
    panel->updateGeometry();
}

int TaskTextFit::need() const
{
    refresh();
    raiseFormFloors(panel);
    refresh();
    return panel->minimumSizeHint().width();
}

void TaskTextFit::give(bool whole)
{
    for (Text& text : texts) {
        if (!text.widget) {
            continue;
        }
        // A width someone else holds meanwhile is left: a pick button's
        // while it blinks (WidgetBlinker, which gives the few letters back)
        const int now = text.widget->minimumWidth();
        if (now != text.few && now != text.whole) {
            continue;
        }
        const int want = whole ? text.whole : text.few;
        if (now != want) {
            text.widget->setMinimumWidth(want);
        }
    }
    given = whole;
}

void TaskTextFit::giveForRoom()
{
    if (!area || texts.empty()) {
        return;
    }
    const bool whole = area->viewport()->width() >= wholeNow;
    if (whole == given) {
        return;
    }
    Base::StateLocker guard(busy);
    give(whole);
    need();
    measured = state();
}

QString TaskTextFit::state() const
{
    QString res = QString::number(given) + QLatin1Char(':')
        + QString::number(panel->minimumSizeHint().width());
    for (const Text& text : texts) {
        if (text.widget) {
            // a blinking button's width is held for it, whichever of its two
            // texts it shows
            const int now = text.widget->minimumWidth();
            const bool held = now != text.few && now != text.whole;
            res += QStringLiteral(",%1/%2/%3/%4")
                       .arg(text.few)
                       .arg(held ? 0 : text.whole)
                       .arg(now)
                       .arg(text.widget->isVisibleTo(panel) ? 1 : 0);
        }
    }
    return res;
}

void TaskTextFit::watch(QWidget* widget)
{
    constexpr const char* watchedKey = "taskTextWatched";
    if (!widget->property(watchedKey).isValid()) {
        widget->setProperty(watchedKey, true);
        widget->installEventFilter(this);
    }
}

void TaskTextFit::watchNumber(QAbstractSpinBox* box)
{
    constexpr const char* watchedKey = "taskNumberWatched";
    QLineEdit* edit = editOf(box);
    if (!edit || box->property(watchedKey).isValid()) {
        return;
    }
    box->setProperty(watchedKey, true);
    // Not at each key: the panel would move under the hand that types. What is
    // typed counts when it is finished, what the program writes at once
    connect(box, &QAbstractSpinBox::editingFinished, timer, qOverload<>(&QTimer::start));
    connect(edit, &QLineEdit::textChanged, timer, [this, edit]() {
        if (!edit->hasFocus()) {
            timer->start();
        }
    });
}

void TaskTextFit::showHead(const QAbstractSpinBox* box)
{
    // A line edit narrower than its text shows the end the cursor is at, the
    // last one: ".04 mm" of 44.04, which reads as a value (register 953)
    QLineEdit* edit = editOf(box);
    if (!edit || edit->hasFocus() || edit->cursorPosition() == 0) {
        return;
    }
    const Room room = textRoom(box);
    if (room.takes > room.has) {
        edit->setCursorPosition(0);
    }
}

void TaskTextFit::check()
{
    if (busy || !area) {
        return;
    }
    Base::StateLocker guard(busy);
    std::vector<Text> found;
    for (auto w : panel->findChildren<QWidget*>()) {
        const QVariant few = w->property(FewKey);
        if (!few.isValid()) {
            continue;
        }
        const int whole = wholeTextWidth(w);
        if (whole <= 0) {
            continue;
        }
        Text text {w, few.toInt(), std::max(whole, few.toInt())};
        if (auto box = qobject_cast<QAbstractSpinBox*>(w)) {
            // A number has no short form: the panel's least width counts it
            // whole, and the names beside it give way first (register 953).
            // It does not shrink again, or a value dragged across 9.99 moved
            // the panel back and forth
            int width = text.whole;
            for (const Text& old : texts) {
                if (old.widget == w) {
                    width = std::max(width, old.whole);
                }
            }
            const int now = w->minimumWidth();
            if (now != width && (now == few.toInt() || w->property(NumberKey).toInt() == now)) {
                w->setMinimumWidth(width);
                w->setProperty(NumberKey, width);
            }
            text.few = text.whole = width;
            watchNumber(box);
            showHead(box);
        }
        else if (auto box = qobject_cast<QComboBox*>(w)) {
            connect(box, &QComboBox::currentTextChanged, timer, qOverload<>(&QTimer::start),
                    Qt::UniqueConnection);
        }
        for (const Text& old : texts) {
            // its text changed while it had the old one's width
            if (old.widget == w && old.whole != text.whole && w->minimumWidth() == old.whole) {
                w->setMinimumWidth(given ? text.whole : text.few);
            }
        }
        found.push_back(text);
        watch(w);
        for (QWidget* p = w->parentWidget(); p && p != panel; p = p->parentWidget()) {
            watch(p);
        }
    }
    texts = std::move(found);
    if (texts.empty()) {
        return;
    }
    if (state() == measured) {
        return;
    }
    give(false);
    const int leastWas = least;
    const int wholeWas = wholeMost;
    least = need();
    give(true);
    wholeNow = need();
    wholeMost = std::max(wholeMost, wholeNow);
    if (area->viewport()->width() < wholeNow) {
        give(false);
        need();
    }
    measured = state();
    FC_LOG("task texts: least " << least << " whole " << wholeNow << " most " << wholeMost
                                << " room " << area->viewport()->width() << " given " << given);
    if (least != leastWas || wholeMost != wholeWas) {
        Q_EMIT changed();
    }
}

bool TaskTextFit::eventFilter(QObject* watched, QEvent* event)
{
    switch (event->type()) {
        case QEvent::LayoutRequest:
            if (!busy) {
                timer->start();
            }
            break;
        case QEvent::Resize:
            if (area && watched == area->viewport() && !busy) {
                giveForRoom();
            }
            else if (qobject_cast<QAbstractSpinBox*>(watched) && !busy) {
                timer->start();  // its edit has the new size after this event
            }
            break;
        case QEvent::Paint:
            if (auto widget = qobject_cast<QWidget*>(watched)) {
                return paintCut(widget);
            }
            break;
        case QEvent::ToolTip:
            if (auto widget = qobject_cast<QWidget*>(watched)) {
                return showWholeTip(widget, static_cast<QHelpEvent*>(event));
            }
            break;
        default:
            break;
    }
    return QObject::eventFilter(watched, event);
}

bool TaskTextFit::paintCut(QWidget* widget)
{
    if (!widget->property(FewKey).isValid() || qobject_cast<ElideCheckBox*>(widget)
        || qobject_cast<ElideLabel*>(widget) || qobject_cast<QAbstractSpinBox*>(widget)
        || qobject_cast<QComboBox*>(widget)) {
        return false;  // the first two do it themselves; a number: showHead()
    }
    const Room room = textRoom(widget);
    if (room.takes <= room.has) {
        return false;
    }
    const QFontMetrics fm(widget->font());
    if (auto label = qobject_cast<QLabel*>(widget)) {
        if (label->frameShape() != QFrame::NoFrame) {
            return false;
        }
        QStylePainter painter(label);
        QStyleOption opt;
        opt.initFrom(label);
        // a style sheet's ground, as QLabel has it drawn
        painter.drawPrimitive(QStyle::PE_Widget, opt);
        const int margin = label->margin();
        const QRect rect = label->contentsRect().adjusted(margin, margin, -margin, -margin);
        painter.drawItemText(rect,
                             static_cast<int>((label->alignment() & Qt::AlignVertical_Mask)
                                              | Qt::AlignLeft),
                             label->palette(), label->isEnabled(),
                             fm.elidedText(labelText(label), Qt::ElideRight, room.has),
                             label->foregroundRole());
        return true;
    }
    auto button = qobject_cast<QAbstractButton*>(widget);
    QStyleOptionButton opt = optionOf(button);
    opt.text = fm.elidedText(button->text(), Qt::ElideRight, std::max(room.has, 0),
                             Qt::TextShowMnemonic);
    QStylePainter painter(widget);
    painter.drawControl(qobject_cast<QCheckBox*>(widget)          ? QStyle::CE_CheckBox
                            : qobject_cast<QRadioButton*>(widget) ? QStyle::CE_RadioButton
                                                                  : QStyle::CE_PushButton,
                        opt);
    return true;
}

bool TaskTextFit::showWholeTip(QWidget* widget, QHelpEvent* event)
{
    if (!widget->property(FewKey).isValid()) {
        return false;
    }
    const Room room = textRoom(widget);
    if (room.takes <= room.has) {
        return false;
    }
    auto label = qobject_cast<QLabel*>(widget);
    auto number = qobject_cast<QAbstractSpinBox*>(widget);
    auto choice = qobject_cast<QComboBox*>(widget);
    const QString whole = label ? labelText(label)
        : number                ? number->text()
        : choice                ? choice->currentText()
                                : plainText(static_cast<QAbstractButton*>(widget)->text());
    QString tip = widget->toolTip();
    if (tip.isEmpty()) {
        tip = whole;
    }
    else if (Qt::mightBeRichText(tip)) {
        tip = QStringLiteral("<p>%1</p>%2").arg(whole.toHtmlEscaped(), tip);
    }
    else {
        tip = whole + QLatin1Char('\n') + tip;
    }
    QToolTip::showText(event->globalPos(), tip, widget);
    return true;
}

#include "moc_TaskTextFit.cpp"  // NOLINT
