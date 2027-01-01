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
# include <QAbstractItemView>
# include <QAbstractScrollArea>
# include <QAbstractSpinBox>
# include <QCheckBox>
# include <QComboBox>
# include <QCoreApplication>
# include <QDialogButtonBox>
# include <QElapsedTimer>
# include <QBoxLayout>
# include <QFormLayout>
# include <QGridLayout>
# include <QGroupBox>
# include <QHelpEvent>
# include <QImage>
# include <QLabel>
# include <QLayout>
# include <QLineEdit>
# include <QPainter>
# include <QPushButton>
# include <QRadioButton>
# include <QScrollArea>
# include <QScrollBar>
# include <QStackedWidget>
# include <QStyleOptionButton>
# include <QStyleOptionComboBox>
# include <QStyleOptionFrame>
# include <QStyleOptionGroupBox>
# include <QStyleOptionSpinBox>
# include <QStylePainter>
# include <QTimer>
# include <QToolTip>
#endif

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <set>

#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/ElideCheckBox.h>
#include <Gui/ElideLabel.h>
#include <Gui/InputField.h>
#include <Gui/WidgetBlinker.h>
#include <Gui/Widgets.h>

#include "TaskTextFit.h"

FC_LOG_LEVEL_INIT("TaskView", true, true)

using namespace Gui::TaskView;

namespace
{

/// fit()'s few letters
constexpr const char* FewKey = "fitMinWidth";
/// And the text it was measured by, for one that blinks: given another text of
/// its own meanwhile, it is measured again
constexpr const char* FewOfKey = "fitMinWidthOf";
/// The least width a number field has from here, that of its value
constexpr const char* NumberKey = "taskNumberWidth";
/// What lostByStyle() found for a button, until its look changes
constexpr const char* LostKey = "taskTextLost";
/// A page of a stack that is not the one shown: its own policy and least width
constexpr const char* PageKey = "taskPageNotShown";
/// The least width the fields of a form have in common (evenFields())
constexpr const char* FieldsKey = "taskFieldsWidth";
/// A box whose title is not its least width any more
constexpr const char* TitleKey = "taskTitleGivesWay";
/// A form's own least width, below what its layout needs (raiseFormFloors())
constexpr const char* FloorKey = "taskFormFloor";
/// A scroll area in a panel that is as wide as the form in it asks
constexpr const char* AreaKey = "taskAreaAsForm";
/// The gap between a form's names and its fields (gapToNames())
constexpr const char* GapKey = "taskFormGap";
/// Set in a .ui: the names in this box are chosen by, none of them has dots
constexpr const char* WholeKey = "keepWholeTexts";
/// On a box of a panel that was fitted, and on all that was in it then
constexpr const char* FittedKey = "taskFitted";
constexpr const char* SeenKey = "taskSeen";
/// On a widget with a form that wraps its long rows
constexpr const char* WrapsKey = "taskFormWraps";
/// The least height such a widget had of its own, where it is given one here
constexpr const char* OwnHeightKey = "taskOwnHeight";
/// ElideLabel keeps this much free on either side of its text
constexpr int ElideLabelPadding = 4;
/// A room in which no text is whole
constexpr int NoRoom = -1;

QString plainText(QString text)
{
    // "&&" is a "&", a single one the mark of the next letter
    text.replace(QLatin1String("&&"), QString(QChar(1)));
    text.remove(QLatin1Char('&'));
    text.replace(QChar(1), QLatin1Char('&'));
    return text;
}

/// `text` as the label would show it: as one line of plain text, or none
QString labelText(const QLabel* label, const QString& text)
{
    if (label->wordWrap() || text.contains(QLatin1Char('\n'))
        || label->textFormat() == Qt::RichText
        || (label->textFormat() == Qt::AutoText && Qt::mightBeRichText(text))) {
        return {};
    }
    return label->buddy() ? plainText(text) : text;
}

/// The label's text as one line of plain text, or none
QString labelText(const QLabel* label)
{
    return labelText(label, label->text());
}

/// The text a button or a label has for itself: not the one it shows by turns
/// while it waits for a pick
QString ownText(const QWidget* w)
{
    if (w->property(Gui::WidgetBlinker::BlinksKey).toBool()) {
        const QStringList texts = w->property(Gui::WidgetBlinker::TextsKey).toStringList();
        if (!texts.isEmpty()) {
            return texts.first();
        }
    }
    if (auto label = qobject_cast<const QLabel*>(w)) {
        return label->text();
    }
    auto button = qobject_cast<const QAbstractButton*>(w);
    return button ? button->text() : QString();
}

/// A label with a short name is whole at every width: "Along x" and "Along y"
/// were both "Alo...", and "16 DoF" was "1..."
bool isShortName(const QLabel* label)
{
    constexpr int shortName = 8;
    const int letters = int(labelText(label, ownText(label)).size());
    return letters > 0 && letters <= shortName;
}

/// How a button draws itself: its option, and the style's names for its parts
struct Drawn
{
    QStyleOptionButton opt;
    QStyle::ControlElement control = QStyle::CE_PushButton;
    QStyle::SubElement contents = QStyle::SE_PushButtonContents;
};

template<class Button>
bool ownOption(const QWidget* widget, QStyleOptionButton& opt)
{
    // initStyleOption() is protected: reached as a class of its own would
    struct Open: Button
    {
        static auto get()
        {
            return &Open::initStyleOption;
        }
    };
    auto button = qobject_cast<const Button*>(widget);
    if (button) {
        (button->*Open::get())(&opt);
    }
    return button != nullptr;
}

/// False for any other widget, a tool button too: its style shortens its text
bool drawnAs(const QWidget* widget, Drawn& drawn)
{
    if (ownOption<QCheckBox>(widget, drawn.opt)) {
        drawn.control = QStyle::CE_CheckBox;
        drawn.contents = QStyle::SE_CheckBoxContents;
        return true;
    }
    if (ownOption<QRadioButton>(widget, drawn.opt)) {
        drawn.control = QStyle::CE_RadioButton;
        drawn.contents = QStyle::SE_RadioButtonContents;
        return true;
    }
    return ownOption<QPushButton>(widget, drawn.opt);
}

/// How a box of other widgets draws itself
QStyleOptionGroupBox boxOption(const QGroupBox* box)
{
    // protected, as a button's
    struct Open: QGroupBox
    {
        static auto get()
        {
            return &Open::initStyleOption;
        }
    };
    QStyleOptionGroupBox opt;
    (box->*Open::get())(&opt);
    return opt;
}

/// How a choice draws itself
QStyleOptionComboBox choiceOption(const QComboBox* box)
{
    // protected, as a button's
    struct Open: QComboBox
    {
        static auto get()
        {
            return &Open::initStyleOption;
        }
    };
    QStyleOptionComboBox opt;
    (box->*Open::get())(&opt);
    return opt;
}

int iconRoom(const QStyleOptionButton& opt)
{
    // the 4 px a style puts between an icon and the text
    return opt.icon.isNull() ? 0 : opt.iconSize.width() + 4;
}

/// The room the widget has for its text and the text's own width
struct Room
{
    int has = 0;
    double takes = 0;

    /// Less than this over is no more than how the numbers are kept
    static constexpr double Slack = 0.02;
    bool fits() const { return takes <= has + Slack; }
};

/// The width of `text` in the widget's font as it is seen: to the end of its
/// last letter, up to a whole pixel of the screen, which its edge is drawn on.
/// In whole pixels of Qt's a text that fits had "..." on a display scaled by 125
/// %, and the two texts of a label that blinks were a pixel apart by turns
/// (registers 1186, 1200)
double textWidth(const QWidget* widget, const QString& text)
{
    if (text.isEmpty()) {
        return 0;
    }
    const QFontMetricsF fm(widget->font());
    // Qt cuts a text at both ends of its room as soon as its figures say that it
    // is wider: one that begins before its place, as the "T" of "Tapered" does by
    // a pixel in Linux's fonts, loses by that, whatever air is after its last
    // letter (register 1214)
    const double after = fm.leftBearing(text.front()) < 0 ? 0 : fm.rightBearing(text.back());
    const double end = fm.horizontalAdvance(text) - std::max(0.0, after);
    const double ratio = widget->devicePixelRatioF();
    return std::ceil(end * ratio - 1e-6) / ratio;
}

/** How much less of a button's text its style draws than its contents have room
 * for. Windows 11's own style cuts 3 px more off a check box' or a radio
 * button's text and 12 off a push button's: "Tapered" read "Taperec", taken for
 * whole, and with no "..." (register 1186). No style says so, so it is seen by a
 * line of underscores too long for the button: as long as it is drawn, as much
 * room is there. Drawn once for each button and look.
 */
int lostByStyle(const QWidget* widget, const Drawn& drawn)
{
    const QVariant known = widget->property(LostKey);
    if (known.isValid()) {
        return known.toInt();
    }
    constexpr int wide = 200;
    QStyleOptionButton opt = drawn.opt;
    opt.rect = QRect(0, 0, wide, std::max(widget->height(), opt.fontMetrics.height() + 8));
    // an icon would move with the text
    opt.icon = QIcon();
    opt.state |= QStyle::State_Enabled;
    // nor is anything to begin to move by it
    opt.styleObject = nullptr;
    const qreal ratio = widget->devicePixelRatioF();
    const auto picture = [&](const QString& text) {
        QImage image(opt.rect.size() * ratio, QImage::Format_ARGB32_Premultiplied);
        image.setDevicePixelRatio(ratio);
        image.fill(widget->palette().color(widget->backgroundRole()));
        QPainter painter(&image);
        painter.setFont(widget->font());
        opt.text = text;
        widget->style()->drawControl(drawn.control, &opt, &painter, widget);
        return image;
    };
    const QImage bare = picture(QStringLiteral(" "));
    const QImage line = picture(QString(wide, QLatin1Char('_')));
    int first = line.width();
    int last = -1;
    for (int y = 0; y < line.height(); ++y) {
        const auto* a = reinterpret_cast<const QRgb*>(bare.constScanLine(y));
        const auto* b = reinterpret_cast<const QRgb*>(line.constScanLine(y));
        for (int x = 0; x < line.width(); ++x) {
            if (a[x] != b[x]) {
                first = std::min(first, x);
                last = std::max(last, x);
            }
        }
    }
    int lost = 0;
    if (last >= first) {
        // of a pixel in part nothing is lost
        const double shown = (last - first + 1) / ratio;
        const int room = widget->style()->subElementRect(drawn.contents, &opt, widget).width();
        lost = std::max(0, static_cast<int>(std::floor(room - shown + Room::Slack)));
    }
    const_cast<QWidget*>(widget)->setProperty(LostKey, lost);
    return lost;
}

/// The edit a number field shows its value in
QLineEdit* editOf(const QAbstractSpinBox* box)
{
    return box->findChild<QLineEdit*>(QString(), Qt::FindDirectChildrenOnly);
}

/** What a line edit needs beside its text: its frame and margins, the cursor,
 * and what stands in it at an end (the mark of an expression,
 * ExpressionBinding, a button that clears it).
 */
int aroundText(const QLineEdit* edit)
{
    constexpr int wide = 1000;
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
    int around = (wide - inEdit) + margins.left() + margins.right() + own
        + std::max(edit->style()->pixelMetric(QStyle::PM_TextCursorWidth, &frame, edit), 1) + 1;
    if (qobject_cast<const Gui::InputField*>(edit)) {
        // Its own style sheet pads the text by its mark: that is in what the
        // style said above, and twice it took 26 px from the names beside it
        return around;
    }
    for (auto mark : edit->findChildren<QWidget*>(QString(), Qt::FindDirectChildrenOnly)) {
        const bool stands = qobject_cast<QLabel*>(mark) || qobject_cast<QAbstractButton*>(mark);
        if (stands && mark->isVisibleTo(edit)) {
            around += mark->width();
        }
    }
    return around;
}

/// What a number field needs beside its value: the frame and the arrows, and
/// what its line edit needs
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
    return (wide - inBox) + aroundText(edit);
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

/** The layouts asked for in the panel, done now. Measured with every text
 * whole, its forms are made as wide at once and are narrow again only in the
 * next turn of the event loop: every name and box in a narrow panel stood
 * wide for a moment (register 982). In rounds: one asks for another above it.
 */
void layOutNow(QWidget* panel)
{
    for (int round = 0; round < 3; ++round) {
        for (auto w : panel->findChildren<QWidget*>()) {
            QCoreApplication::sendPostedEvents(w, QEvent::LayoutRequest);
        }
        QCoreApplication::sendPostedEvents(panel, QEvent::LayoutRequest);
    }
}

/// The width of a text whose widget puts the "..." itself: it goes by the whole
/// advance, a part of a pixel more than what is seen, and "Include in depth" had
/// them with all the room it was given (register 1116)
double ownCutWidth(const QWidget* widget, const QString& text)
{
    return std::max(textWidth(widget, text),
                    std::ceil(QFontMetricsF(widget->font()).horizontalAdvance(text)));
}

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
            return {has, ownCutWidth(widget, text)};
        }
        return {has, textWidth(widget, text)};
    }
    if (auto box = qobject_cast<const QComboBox*>(widget)) {
        const int takes = fm.horizontalAdvance(box->currentText());
        return {box->width() - (widthOfChoice(box, takes) - takes), double(takes)};
    }
    if (auto box = qobject_cast<const QAbstractSpinBox*>(widget)) {
        const QLineEdit* edit = editOf(box);
        if (!edit || edit->text().isEmpty()) {
            return {};
        }
        return {box->width() - aroundNumber(box, edit),
                QFontMetricsF(edit->font()).horizontalAdvance(edit->text())};
    }
    if (auto edit = qobject_cast<const QLineEdit*>(widget)) {
        if (edit->displayText().isEmpty()) {
            return {};
        }
        return {edit->width() - aroundText(edit),
                QFontMetricsF(edit->font()).horizontalAdvance(edit->displayText())};
    }
    Drawn drawn;
    if (!drawnAs(widget, drawn) || drawn.opt.text.isEmpty()) {
        return {};
    }
    const QRect contents = widget->style()->subElementRect(drawn.contents, &drawn.opt, widget);
    const QString text = plainText(drawn.opt.text);
    return {contents.width() - iconRoom(drawn.opt) - lostByStyle(widget, drawn),
            qobject_cast<const Gui::ElideCheckBox*>(widget) ? ownCutWidth(widget, text)
                                                       : textWidth(widget, text)};
}

/// The room a box of other widgets has for its title, and the title's width
Room titleRoom(const QGroupBox* box)
{
    const QString title = plainText(box->title());
    if (title.isEmpty()) {
        return {};
    }
    const QStyleOptionGroupBox opt = boxOption(box);
    const QStyle* style = box->style();
    const auto place = [&](QStyle::SubControl part) {
        const QRect rect = style->subControlRect(QStyle::CC_GroupBox, &opt, part, box);
        return QStyle::visualRect(opt.direction, opt.rect, rect);
    };
    int mark = 0;
    int left = std::max(place(QStyle::SC_GroupBoxLabel).left(), 0);
    if (box->isCheckable()) {
        const int before = std::max(place(QStyle::SC_GroupBoxCheckBox).left(), 0);
        mark = std::max(left - before, 0);
        left = before;
    }
    // as much free after it as there is before
    return {box->width() - mark - 2 * left, textWidth(box, title)};
}

/// `text` with "..." for the end of it, whole in `room`. QFontMetrics counts in
/// whole pixels, and one it finds to fit may lack a part of one
QString shortened(const QWidget* widget, const QString& text, int room, int flags)
{
    const QFontMetrics fm(widget->font());
    QString cut;
    for (int less = 0; less < 4; ++less) {
        cut = fm.elidedText(text, Qt::ElideRight, std::max(room - less, 0), flags);
        const QString shown = flags & Qt::TextShowMnemonic ? plainText(cut) : cut;
        if (textWidth(widget, shown) <= room + Room::Slack) {
            break;
        }
    }
    return cut;
}

/// The width the widget takes to show its text whole; 0 for one that shows no
/// text of its own, or wraps it. `more`: for a text that takes as much more
/// than the one it shows
int wholeTextWidth(const QWidget* widget, double more = 0)
{
    Room room = textRoom(widget);
    if (room.takes <= 0) {
        return 0;
    }
    room.takes += more;
    const int takes = static_cast<int>(std::ceil(room.takes - Room::Slack));
    if (qobject_cast<const QAbstractSpinBox*>(widget) || qobject_cast<const QComboBox*>(widget)) {
        return takes + widget->width() - room.has;
    }
    if (auto edit = qobject_cast<const QLineEdit*>(widget)) {
        // a text may be of any length: no more than it would like anyway
        return std::min(takes + widget->width() - room.has, edit->sizeHint().width());
    }
    Drawn drawn;
    if (!drawnAs(widget, drawn)) {
        // Not Qt's own hint, as for a button below
        return takes + widget->width() - room.has;
    }
    // What the style puts round the text, asked at a width of its own: the
    // button may be narrower than its frame now
    drawn.opt.rect = QRect(0, 0, 1000, std::max(widget->height(), 1));
    // Not Qt's own hint, which has a few px of air more: with them a text that
    // fits was cut in a page that had room for it and not for them (1186)
    return takes + iconRoom(drawn.opt) + lostByStyle(widget, drawn) + drawn.opt.rect.width()
        - widget->style()->subElementRect(drawn.contents, &drawn.opt, widget).width();
}

/// A stack asks for the width of the page it shows, not for the widest one's.
/// A page's least width of its own is asked for whatever its policy is
void countShownPage(QStackedWidget* stack)
{
    for (int i = 0; i < stack->count(); ++i) {
        QWidget* page = stack->widget(i);
        const QVariant own = page->property(PageKey);
        const bool shown = i == stack->currentIndex();
        if (own.isValid() != shown) {
            continue;
        }
        QSizePolicy policy = page->sizePolicy();
        if (shown) {
            const QPoint kept = own.toPoint();
            policy.setHorizontalPolicy(static_cast<QSizePolicy::Policy>(kept.x()));
            page->setMinimumWidth(kept.y());
            page->setProperty(PageKey, QVariant());
        }
        else {
            // a page may be made to count for nothing by the panel's own code
            // while it is not shown (the primitives')
            const auto was = policy.horizontalPolicy() == QSizePolicy::Ignored
                ? QSizePolicy::Preferred
                : policy.horizontalPolicy();
            page->setProperty(PageKey, QPoint(was, page->minimumWidth()));
            policy.setHorizontalPolicy(QSizePolicy::Ignored);
            page->setMinimumWidth(0);
        }
        page->setSizePolicy(policy);
    }
}

/** Qt lets no box be narrower than its title, which held whole panels ("Attachment
 * Offset (inactive - not attached):"). A few letters now; what is in the box is
 * counted by raiseFormFloors(), which is why a box in a scroll area of the
 * panel's own, where that does not look, is left as it is
 */
void freeTitle(QGroupBox* box, const QWidget* root)
{
    if (box->title().isEmpty() || !box->layout() || box->minimumWidth() > 0
        || box->property(TitleKey).isValid()) {
        return;
    }
    for (auto p = box->parentWidget(); p && p != root; p = p->parentWidget()) {
        if (qobject_cast<QAbstractScrollArea*>(p)) {
            return;
        }
    }
    box->setProperty(TitleKey, true);
    box->setMinimumWidth(QFontMetrics(box->font()).averageCharWidth() * 10);
}

/// What a scroll area takes to show the form in it without scrolling across
int leastOfArea(const QScrollArea* area)
{
    return area->widget()->minimumSizeHint().width() + 2 * area->frameWidth()
        + area->style()->pixelMetric(QStyle::PM_ScrollBarExtent, nullptr, area);
}

/// A text wider than this holds a panel by itself: about thirty letters
int longText(const QWidget* w)
{
    return QFontMetrics(w->font()).averageCharWidth() * 30;
}

/// Whether a text has the whole width of its layout for itself, or could have:
/// a second line of it stands beside nothing
bool aloneInRow(const QLabel* label)
{
    const QWidget* parent = label->parentWidget();
    if (!parent) {
        return false;
    }
    QList<QLayout*> layouts = parent->findChildren<QLayout*>();
    if (parent->layout() && !layouts.contains(parent->layout())) {
        layouts.prepend(parent->layout());
    }
    for (auto layout : layouts) {
        const int index = layout->indexOf(label);
        if (index < 0) {
            continue;
        }
        if (auto grid = qobject_cast<QGridLayout*>(layout)) {
            int row = 0;
            int column = 0;
            int rows = 0;
            int columns = 0;
            grid->getItemPosition(index, &row, &column, &rows, &columns);
            return columns == grid->columnCount();
        }
        if (auto form = qobject_cast<QFormLayout*>(layout)) {
            int row = 0;
            QFormLayout::ItemRole role = QFormLayout::LabelRole;
            form->getItemPosition(index, &row, &role);
            return role == QFormLayout::SpanningRole;
        }
        auto box = qobject_cast<QBoxLayout*>(layout);
        return box
            && (box->direction() == QBoxLayout::TopToBottom
                || box->direction() == QBoxLayout::BottomToTop);
    }
    return false;
}

/** The gap between the names and the fields of a form that wraps its long rows,
 * made a part of each name. Qt leaves the gap out where it judges whether both
 * have room in a row, and the field was pushed past the edge by up to as much.
 */
void gapToNames(QFormLayout* form)
{
    if (!form->property(GapKey).isValid()) {
        form->setProperty(GapKey, std::max(form->horizontalSpacing(), 0));
        form->setHorizontalSpacing(0);
    }
    const int gap = form->property(GapKey).toInt();
    for (int row = 0; row < form->rowCount(); ++row) {
        const QLayoutItem* item = form->itemAt(row, QFormLayout::LabelRole);
        QWidget* name = item ? item->widget() : nullptr;
        if (!name || name->property(GapKey).isValid()) {
            continue;
        }
        name->setProperty(GapKey, gap);
        const bool own = name->minimumWidth() > 0;
        if (qobject_cast<QLabel*>(name)) {
            QMargins margins = name->contentsMargins();
            if (name->isRightToLeft()) {
                margins.setLeft(margins.left() + gap);
            }
            else {
                margins.setRight(margins.right() + gap);
            }
            name->setContentsMargins(margins);
        }
        else if (!own) {
            name->setMinimumWidth(name->minimumSizeHint().width() + gap);
        }
        if (own) {
            name->setMinimumWidth(name->minimumWidth() + gap);
        }
    }
}

/// Whether it shows a value to be read whole, a number with its unit, or a
/// choice: what least width its form gives it is a floor, not enough for it
bool holdsNumber(const QWidget* w)
{
    return qobject_cast<const QAbstractSpinBox*>(w) || qobject_cast<const Gui::InputField*>(w);
}

/// What a choice has to show at least: its texts, each to its third letter
int fewOfChoice(const QComboBox* box)
{
    constexpr int looked = 50;
    const QFontMetrics fm(box->font());
    int few = box->count() > 0 ? 0 : fm.averageCharWidth() * 6;
    for (int i = 0; i < std::min(box->count(), looked); ++i) {
        const QString text = box->itemText(i);
        few = std::max(few,
                       std::min(fm.horizontalAdvance(text),
                                fm.horizontalAdvance(text.left(3) + QStringLiteral("..."))));
    }
    if (box->isEditable()) {
        // eight letters of what may be typed, or as many as the panel's own code
        // says it takes, and not under five: a datum is "A", its modifier "M"
        const int own = box->minimumContentsLength();
        few = std::max(few, fm.averageCharWidth() * (own > 0 ? std::clamp(own, 5, 8) : 8));
    }
    return widthOfChoice(box, few);
}

/// How much more its own text takes than the one it shows: 0 but while it blinks
int moreOfOwn(const QWidget* w)
{
    if (!w->property(Gui::WidgetBlinker::BlinksKey).toBool()) {
        return 0;
    }
    auto label = qobject_cast<const QLabel*>(w);
    auto button = qobject_cast<const QAbstractButton*>(w);
    if (!label && !button) {
        return 0;
    }
    const QString shown = label ? label->text() : button->text();
    return static_cast<int>(
        std::ceil(textWidth(w, plainText(ownText(w))) - textWidth(w, plainText(shown))));
}

/// The few letters of a widget with a text, or a value; 0 for any other.
/// One that blinks is measured by its own text: what it gets here is what it
/// has once the blinking ends, and by the other one a button stayed wider
/// than it was (register 1669)
int fewLetters(QWidget* w)
{
    const QFontMetrics fm(w->font());
    const QString own = ownText(w);
    // about six letters of a text, eight of a value
    const int letters = fm.averageCharWidth() * 6;
    auto textWidth = [&](const QString& text) {
        QString plain = text;
        plain.remove(QLatin1Char('&'));
        return std::min(fm.horizontalAdvance(plain), letters);
    };
    if (auto button = qobject_cast<QCheckBox*>(w)) {
        QStyleOptionButton opt;
        opt.initFrom(button);
        return button->style()->pixelMetric(QStyle::PM_IndicatorWidth, &opt, button)
            + button->style()->pixelMetric(QStyle::PM_CheckBoxLabelSpacing, &opt, button)
            + textWidth(own);
    }
    if (auto button = qobject_cast<QRadioButton*>(w)) {
        QStyleOptionButton opt;
        opt.initFrom(button);
        return button->style()->pixelMetric(QStyle::PM_ExclusiveIndicatorWidth, &opt, button)
            + button->style()->pixelMetric(QStyle::PM_RadioButtonLabelSpacing, &opt, button)
            + textWidth(own);
    }
    if (auto button = qobject_cast<QAbstractButton*>(w)) {
        if (own.isEmpty()) {
            // The icon and a frame: a look with wide margins for a button's
            // text put them round an icon as well, and four in a row held the
            // panel (TechDraw's section: 88 px each in Light and Dark). A
            // button that is a colour: as much of it as a few letters
            if (qobject_cast<Gui::ColorButton*>(w)) {
                return letters;
            }
            return qobject_cast<QPushButton*>(w) && !button->icon().isNull()
                ? button->iconSize().width() + fm.averageCharWidth()
                : 0;
        }
        // a push or tool button: its text (or icon) and a little room. No dots
        // for a text of three letters: what it takes, with the look's margins
        if (qobject_cast<QPushButton*>(w) && plainText(own).size() <= 3) {
            return wholeTextWidth(w, moreOfOwn(w));
        }
        int want = textWidth(own) + fm.height();
        if (!button->icon().isNull()) {
            want += button->iconSize().width() + fm.averageCharWidth();
        }
        return want;
    }
    if (qobject_cast<QAbstractSpinBox*>(w)) {
        // eight letters of value, the arrows and the frame
        return fm.averageCharWidth() * 8 + fm.height() + 2 * fm.averageCharWidth();
    }
    if (auto box = qobject_cast<QComboBox*>(w)) {
        return fewOfChoice(box);
    }
    if (qobject_cast<QLineEdit*>(w)) {
        return w->minimumSizeHint().width();
    }
    auto label = qobject_cast<QLabel*>(w);
    if (!label || label->wordWrap() || own.isEmpty() || label->minimumWidth() > 0) {
        return 0;
    }
    const bool plain = !labelText(label, own).isEmpty();
    const int likes = label->minimumSizeHint().width() + moreOfOwn(w);
    if ((!plain || aloneInRow(label)) && likes > longText(label)) {
        // an explanation goes on in a second line, none of it lost
        label->setWordWrap(true);
        return 0;
    }
    if (isShortName(label)) {
        return likes;
    }
    return !plain ? 0 : textWidth(own);
}

/// What a widget is to have at least: a few letters, never more than Qt would have it
int leastForText(QWidget* w)
{
    return std::min(fewLetters(w), w->minimumSizeHint().width() + moreOfOwn(w));
}

/** What a widget's layout needs, with the names of its forms. A form that wraps
 * its long rows leaves a name with a line to itself out of its least width: it
 * ran past the edge ("Number of segments per edge" of a Netgen mesh).
 */
int leastOfLayout(QLayout* layout)
{
    int least = layout->totalMinimumSize().width();
    const int around = layout->contentsMargins().left() + layout->contentsMargins().right();
    QList<QFormLayout*> forms = layout->findChildren<QFormLayout*>();
    if (auto own = qobject_cast<QFormLayout*>(layout)) {
        forms.append(own);
    }
    for (auto form : forms) {
        if (form->rowWrapPolicy() != QFormLayout::WrapLongRows) {
            continue;
        }
        const int more = form == layout
            ? around
            : around + form->contentsMargins().left() + form->contentsMargins().right();
        for (int row = 0; row < form->rowCount(); ++row) {
            const QLayoutItem* name = form->itemAt(row, QFormLayout::LabelRole);
            if (name && name->widget() && !name->isEmpty()) {
                least = std::max(least, name->minimumSize().width() + more);
            }
        }
    }
    return least;
}

/// The widgets in one, each before those in it, less what is in the pages of a
/// stack that are not shown: they count for nothing (countShownPage()), and a
/// panel with a page for each kind of primitive has eight times what is seen
void collectShown(QWidget* root, std::vector<QWidget*>& found)
{
    for (auto child : root->children()) {
        if (!child->isWidgetType()) {
            continue;
        }
        auto widget = static_cast<QWidget*>(child);
        found.push_back(widget);
        if (!widget->property(PageKey).isValid()) {
            collectShown(widget, found);
        }
    }
}

/// An item view's editors are sized by its cells, a spin box's line edit and a
/// combo box's list by their owner
bool sizedByOwner(const QWidget* widget, const QWidget* root)
{
    for (auto p = widget->parentWidget(); p && p != root; p = p->parentWidget()) {
        if (qobject_cast<const QAbstractItemView*>(p) || qobject_cast<const QAbstractSpinBox*>(p)
            || qobject_cast<const QComboBox*>(p)) {
            return true;
        }
    }
    return false;
}

}  // namespace

void TaskTextFit::fitAdded()
{
    std::set<QWidget*> boxes;
    for (auto w : panel->findChildren<QWidget*>()) {
        if (w->property(SeenKey).isValid()) {
            continue;
        }
        QWidget* box = w->parentWidget();
        while (box && box != panel && !box->property(FittedKey).isValid()) {
            box = box->parentWidget();
        }
        if (!box || box == panel) {
            continue;
        }
        if (sizedByOwner(w, box)) {
            w->setProperty(SeenKey, true);
            continue;
        }
        w->ensurePolished();
        boxes.insert(box);
    }
    for (auto box : boxes) {
        fit(box);
    }
}

void TaskTextFit::fit(QWidget* root)
{
    if (!root) {
        return;
    }
    // A form's names stand in a column as wide as the longest of them, whatever
    // least width they have: with less room the fields were pushed past the
    // edge, although the form said it fits. In a row that has none for both the
    // field goes below its name. That is judged by the least width of the name,
    // which so stays its whole one: with the line to itself it has the room
    // -- as long as a panel of 280 px has that room
    constexpr int widestName = 250;
    std::set<const QWidget*> names;
    for (auto form : root->findChildren<QFormLayout*>()) {
        if (form->rowWrapPolicy() == QFormLayout::DontWrapRows) {
            form->setRowWrapPolicy(QFormLayout::WrapLongRows);
        }
        if (form->rowWrapPolicy() == QFormLayout::WrapLongRows) {
            gapToNames(form);
        }
        for (int row = 0; row < form->rowCount(); ++row) {
            const QLayoutItem* name = form->itemAt(row, QFormLayout::LabelRole);
            if (name && name->widget() && form->itemAt(row, QFormLayout::FieldRole)
                && name->widget()->minimumSizeHint().width() <= widestName) {
                names.insert(name->widget());
            }
        }
    }
    root->setProperty(FittedKey, true);
    for (auto w : root->findChildren<QWidget*>()) {
        const bool inside = sizedByOwner(w, root);
        w->setProperty(SeenKey, true);
        // a widget that keeps its own width: a reference row's buttons, the
        // row's table alone giving way (register 771)
        if (inside || names.count(w) || w->property("keepOwnWidth").toBool()) {
            continue;
        }

        if (auto stack = qobject_cast<QStackedWidget*>(w)) {
            countShownPage(stack);
            constexpr const char* watchedKey = "taskPagesWatched";
            if (!stack->property(watchedKey).isValid()) {
                stack->setProperty(watchedKey, true);
                connect(stack, &QStackedWidget::currentChanged, stack, [stack]() {
                    countShownPage(stack);
                });
            }
        }

        if (auto box = qobject_cast<QGroupBox*>(w)) {
            freeTitle(box, root);
        }

        // A container that will not go below its preferred width holds the
        // whole panel however narrow its widgets can go: its policy made
        // one that can shrink, growing as it did (Hole's form: Minimum in
        // its .ui, 368 px of its 260 px minimum)
        if (w->layout() && w->minimumWidth() == 0) {
            QSizePolicy policy = w->sizePolicy();
            switch (policy.horizontalPolicy()) {
                case QSizePolicy::Minimum:
                    policy.setHorizontalPolicy(QSizePolicy::Preferred);
                    break;
                case QSizePolicy::MinimumExpanding:
                    policy.setHorizontalPolicy(QSizePolicy::Expanding);
                    break;
                case QSizePolicy::Fixed:
                    policy.setHorizontalPolicy(QSizePolicy::Maximum);
                    break;
                case QSizePolicy::Ignored:
                    // a form that asks for nothing is cut by the panel; a page
                    // of a stack is made so while it is not shown
                    if (!qobject_cast<QStackedWidget*>(w->parentWidget())) {
                        policy.setHorizontalPolicy(QSizePolicy::Preferred);
                    }
                    break;
                default:
                    break;
            }
            if (policy != w->sizePolicy()) {
                w->setSizePolicy(policy);
            }
        }

        // One its parent's code places itself, by widths of its own
        // (PMI's name with a button beside it), and one held below its text
        // by a maximum: a minimum above either would push it over the next
        // -- unless a look's own least width is above the maximum: then it is
        // what holds the button (86 px each for the robot's "|<" and "<")
        if (!w->parentWidget()->layout()
            || (w->maximumWidth() < w->minimumSizeHint().width()
                && w->minimumWidth() <= w->maximumWidth())) {
            continue;
        }
        // never wider than Qt would have it
        const bool choice = qobject_cast<QComboBox*>(w);
        const int want = choice ? fewLetters(w) : leastForText(w);
        // a least width set here before is judged anew: the font may have changed
        const QVariant before = w->property(FewKey);
        const bool own = before.isValid() && before.toInt() == w->minimumWidth();
        if (want <= 0
            || (!own && w->minimumWidth() > 0 && w->minimumWidth() <= want && !choice
                && !holdsNumber(w))) {
            continue;
        }
        w->setMinimumWidth(want);
        // for a blinking button to come back to (TaskFeatureParameters)
        w->setProperty(FewKey, want);
        w->setProperty(FewOfKey, ownText(w));
    }
    // A form in a scroll area of its own is one more to be seen across without
    // scrolling, unless it is far wider than a panel may be. A little over, in a
    // look with wide margins, the panel is that much wider and nothing is cut
    constexpr int widest = 344;
    for (auto area : root->findChildren<QScrollArea*>()) {
        const QWidget* form = area->widget();
        if (form && form->layout() && area->widgetResizable() && area->minimumWidth() == 0
            && leastOfArea(area) <= widest) {
            area->setProperty(AreaKey, true);
        }
    }
    // what was set above is not in the layouts yet, those in a layout least of all
    for (auto layout : root->findChildren<QLayout*>()) {
        layout->invalidate();
    }
    raiseFormFloors(root);
}

void TaskTextFit::fitButtons(QDialogButtonBox* box)
{
    for (auto button : box->buttons()) {
        button->ensurePolished();
        const int whole = wholeTextWidth(button);
        if (whole > 0
            && whole < std::max(button->minimumSizeHint().width(), button->minimumWidth())) {
            button->setMinimumWidth(whole);
        }
    }
}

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
bool TaskTextFit::raiseFormFloors(QWidget* panel)
{
    bool moved = false;
    std::vector<QWidget*> all;
    collectShown(panel, all);
    for (auto it = all.crbegin(); it != all.crend(); ++it) {
        QWidget *w = *it;
        if (w->property(AreaKey).isValid()) {
            auto area = static_cast<QScrollArea*>(w);
            const int least = area->widget() ? leastOfArea(area) : 0;
            if (least != area->minimumWidth()) {
                area->setMinimumWidth(least);
                moved = true;
            }
            continue;
        }
        QLayout *l = w->layout();
        // a page not shown counts for nothing (countShownPage())
        if (!l || w->property(PageKey).isValid())
            continue;
        QVariant floor = w->property(FloorKey);
        if (!floor.isValid()) {
            // a widget with a layout and no minimum of its own has 0 here:
            // its least width is its layout's already, unless its code says
            // less (TechDraw's field of a vector: 200 px of 280, and the field
            // stood over its name)
            if (w->minimumWidth() <= 0
                && w->minimumSizeHint().width() >= leastOfLayout(l))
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
            w->setProperty(FloorKey, floor);
        }
        const int least = std::max(floor.toInt(), leastOfLayout(l));
        if (least != w->minimumWidth()) {
            w->setMinimumWidth(least);
            moved = true;
        }
    }
    return moved;
}

void TaskTextFit::refresh() const
{
    // updateGeometry() tells the outermost layout of a parent only; the rows
    // inside it kept what their widgets asked before, until the next layout
    // pass, and the panel read the same least width with either set of widths
    std::vector<QWidget*> shown {panel};
    collectShown(panel, shown);
    for (auto widget : shown) {
        if (auto layout = widget->layout()) {
            layout->invalidate();
            for (auto inner : layout->findChildren<QLayout*>()) {
                inner->invalidate();
            }
        }
    }
    // And every widget above a text, each once: not the layouts' own alone. A
    // splitter has none, and what it asked was kept in the layout it stands
    // in: a pattern's panel had its whole width for its least one
    std::set<QWidget*> told;
    const std::set<QWidget*> counted(shown.begin(), shown.end());
    for (const Text& text : texts) {
        if (!counted.count(text.widget)) {
            continue;
        }
        for (QWidget* w = text.widget; w && told.insert(w).second && w != panel;
             w = w->parentWidget()) {
            w->updateGeometry();
        }
    }
    panel->updateGeometry();
}

int TaskTextFit::need() const
{
    refresh();
    if (raiseFormFloors(panel)) {
        refresh();
    }
    return panel->minimumSizeHint().width();
}

int TaskTextFit::stepOf(int room) const
{
    int step = -1;
    for (const Text& text : texts) {
        if (text.from <= room) {
            step = std::max(step, text.from);
        }
    }
    return step;
}

// The names side by side in a panel are what the user chooses by: "Displacement
// X", "Y" and "Z" were all "Dis...". Each has the letters it takes to be another
// one than its neighbours
void TaskTextFit::tellApart(std::vector<Text>& found)
{
    struct Name
    {
        Text* text;
        QString whole;
        QString cut;
        int around;
    };
    std::map<const QWidget*, std::vector<Name>> boxes;
    for (Text& text : found) {
        QWidget* w = text.widget;
        auto label = qobject_cast<QLabel*>(w);
        auto button = qobject_cast<QAbstractButton*>(w);
        if ((!label && !button) || text.few >= text.whole
            || w->property(WidgetBlinker::BlinksKey).toBool()) {
            continue;
        }
        const int takes = static_cast<int>(std::ceil(textRoom(w).takes - Room::Slack));
        Name name {&text, label ? labelText(label) : plainText(button->text()), {},
                   text.whole - takes};
        name.cut = shortened(w, name.whole, text.few - name.around, 0);
        boxes[w->parentWidget()].push_back(name);
    }
    for (auto& [box, names] : boxes) {
        for (std::size_t i = 0; i < names.size(); ++i) {
            for (std::size_t j = i + 1; j < names.size(); ++j) {
                Name& a = names[i];
                Name& b = names[j];
                if (a.whole == b.whole) {
                    continue;
                }
                bool more = true;
                while (more && a.cut == b.cut) {
                    more = false;
                    for (Name* name : {&a, &b}) {
                        if (name->text->few < name->text->whole) {
                            const int few = ++name->text->few;
                            name->cut = few == name->text->whole
                                ? name->whole
                                : shortened(name->text->widget, name->whole, few - name->around, 0);
                            more = true;
                        }
                    }
                }
            }
        }
        for (const Name& name : names) {
            QWidget* w = name.text->widget;
            const int few = w->property(FewKey).toInt();
            if (few != name.text->few) {
                if (w->minimumWidth() == few) {
                    w->setMinimumWidth(name.text->few);
                }
                w->setProperty(FewKey, name.text->few);
            }
        }
    }
}

void TaskTextFit::measure()
{
    give(NoRoom);
    least = need();
    high = panel->minimumSizeHint().height();
    // The width the page needs with each of them whole by itself. With others
    // whole as well it needs that much at least
    std::set<std::pair<int, std::size_t>> cut;
    std::vector<std::size_t> unseen;
    for (std::size_t i = 0; i < texts.size(); ++i) {
        Text& text = texts[i];
        text.from = 0;
        if (!text.widget || text.whole <= text.few || text.widget->minimumWidth() != text.few) {
            continue;
        }
        // Not shown it takes nothing and is not asked for: that is most of
        // them, and each costs a reckoning of the layouts. Whole with the
        // last ones, lest it widens a narrow panel as it is shown; state()
        // has it measured then
        if (!text.widget->isVisibleTo(panel)) {
            unseen.push_back(i);
            continue;
        }
        text.widget->setMinimumWidth(text.whole);
        cut.emplace(need(), i);
        text.widget->setMinimumWidth(text.few);
    }
    // Then one after the other, each time the one the page needs the least
    // width for beside those whole already: the first of a column pays for it,
    // the shorter ones are whole with it, and one that does not fit yet keeps
    // none waiting that does (register 1173). A wider page only adds to them.
    // What a text was last found to need is its least: only one that now needs
    // more than another's least is put back. Asked once beside the same ones
    // whole, it is taken and not asked again, so this ends whatever the layouts
    // answer
    wholeNow = least;
    std::size_t taken = 0;
    std::vector<std::size_t> askedBeside(texts.size(), 0);
    while (!cut.empty()) {
        const auto [known, i] = *cut.begin();
        cut.erase(cut.begin());
        texts[i].widget->setMinimumWidth(texts[i].whole);
        int asks = known;
        if (askedBeside[i] != taken) {
            asks = need();
            if (asks > wholeNow && !cut.empty() && cut.begin()->first < asks) {
                texts[i].widget->setMinimumWidth(texts[i].few);
                cut.emplace(asks, i);
                askedBeside[i] = taken;
                continue;
            }
        }
        wholeNow = std::max(wholeNow, asks);
        texts[i].from = wholeNow;
        ++taken;
    }
    for (std::size_t i : unseen) {
        texts[i].widget->setMinimumWidth(texts[i].whole);
        texts[i].from = wholeNow;
    }
    need();
    high = std::max(high, panel->minimumSizeHint().height());
    given = stepOf(wholeNow);
    measureForms();
}

void TaskTextFit::measureForms()
{
    // Every name beside its field, and the text of the field whole: what the
    // page is opened at. Narrower, a form asks for less and wraps rows
    std::vector<QFormLayout*> wrapped;
    for (auto form : panel->findChildren<QFormLayout*>()) {
        if (form->rowWrapPolicy() == QFormLayout::WrapLongRows) {
            form->setRowWrapPolicy(QFormLayout::DontWrapRows);
            wrapped.push_back(form);
        }
    }
    std::vector<std::pair<QWidget*, int>> had;
    for (const Text& text : texts) {
        if (text.widget && text.wish > text.widget->minimumWidth()) {
            had.emplace_back(text.widget, text.widget->minimumWidth());
            text.widget->setMinimumWidth(text.wish);
        }
    }
    // and the titles of its boxes
    std::vector<std::pair<QWidget*, QVariant>> floors;
    for (auto box : panel->findChildren<QGroupBox*>()) {
        if (box->property(TitleKey).isValid() && box->isVisibleTo(panel)) {
            const Room room = titleRoom(box);
            floors.emplace_back(box, box->property(FloorKey));
            box->setProperty(FloorKey,
                             static_cast<int>(std::ceil(room.takes)) + box->width() - room.has);
        }
    }
    wholeNow = std::max(wholeNow, need());
    for (const auto& [box, floor] : floors) {
        box->setProperty(FloorKey, floor);
    }
    for (const auto& [widget, width] : had) {
        widget->setMinimumWidth(width);
    }
    for (auto form : wrapped) {
        form->setRowWrapPolicy(QFormLayout::WrapLongRows);
    }
    need();
}

/** One least width for all the fields of a form that wraps its long rows. Qt
 * judges row by row whether a name and its field stand side by side, and then
 * has all such fields begin behind the widest of these names: one with a short
 * name and a wide field was pushed past the form's edge by another's name. With
 * the same width asked by each, a row is side by side only where all of them
 * have the room.
 */
void TaskTextFit::evenFields(std::vector<Text>& found)
{
    std::map<const QWidget*, Text*> textOf;
    for (Text& text : found) {
        textOf[text.widget] = &text;
    }
    for (auto form : panel->findChildren<QFormLayout*>()) {
        if (form->rowWrapPolicy() != QFormLayout::WrapLongRows) {
            continue;
        }
        // a row may be added at any time
        gapToNames(form);
        if (auto holder = form->parentWidget()) {
            holder->setProperty(WrapsKey, true);
            watch(holder);
            heighten(holder);
        }
        const auto each = [&](const auto& use) {
            for (int row = 0; row < form->rowCount(); ++row) {
                const QLayoutItem* name = form->itemAt(row, QFormLayout::LabelRole);
                const QLayoutItem* field = form->itemAt(row, QFormLayout::FieldRole);
                if (name && field && field->widget()) {
                    auto it = textOf.find(field->widget());
                    use(field->widget(), it == textOf.end() ? nullptr : it->second);
                }
            }
        };
        int width = form->property(FieldsKey).toInt();
        each([&](QWidget* field, const Text* text) {
            if (!field->isHidden()) {
                width = std::max(width,
                                 text ? text->few : QWidgetItem(field).minimumSize().width());
            }
        });
        form->setProperty(FieldsKey, width);
        each([&](QWidget* field, Text* text) {
            if (field->maximumWidth() < width
                || field->sizePolicy().horizontalPolicy() == QSizePolicy::Fixed) {
                return;
            }
            if (text) {
                text->wish = text->whole;
                text->few = text->whole = width;
            }
            if (field->minimumWidth() < width || (text && field->minimumWidth() != width)) {
                field->setMinimumWidth(width);
            }
        });
    }
}

void TaskTextFit::give(int room)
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
        const int want = text.from <= room ? text.whole : text.few;
        if (now != want) {
            text.widget->setMinimumWidth(want);
        }
    }
    given = stepOf(room);
}

int TaskTextFit::room() const
{
    // Not the view inside the bars: what is given moves them. A pick button
    // that began to blink was held wider than it was measured at, the page got
    // a bar across, which took the height it just fitted in, so one down came
    // too; in the room left fewer were whole, both bars went, and all of it
    // began again, with no turn for the timer that would have measured the
    // button (register 1178). So the largest view, less the bar down where the
    // page's height asks for one, a height that is the same whichever texts are
    // whole. That of a page that wraps is not: the bar always counts there, as
    // it does in the width a dock is asked for (TaskView::aroundPanel())
    const QSize view = area->maximumViewportSize();
    const QScrollBar* bar = area->verticalScrollBar();
    const bool wraps = panel->layout() && panel->layout()->hasHeightForWidth();
    if (area->verticalScrollBarPolicy() != Qt::ScrollBarAsNeeded
        || (!wraps && high <= view.height())
        || bar->style()->styleHint(QStyle::SH_ScrollBar_Transient, nullptr, bar)) {
        return view.width();
    }
    int takes = bar->sizeHint().width();
    if (area->frameShape() == QFrame::StyledPanel
        && area->style()->styleHint(QStyle::SH_ScrollView_FrameOnlyAroundContents, nullptr, area)) {
        takes += area->style()->pixelMetric(QStyle::PM_ScrollView_ScrollBarSpacing, nullptr, area);
    }
    return view.width() - takes;
}

void TaskTextFit::giveForRoom()
{
    if (!area || texts.empty()) {
        return;
    }
    const int now = room();
    if (stepOf(now) == given) {
        return;
    }
    Base::StateLocker guard(busy);
    give(now);
    need();
    measured = state();
}

void TaskTextFit::reckonHeight()
{
    high = 0;
    for (int each : {NoRoom, std::numeric_limits<int>::max()}) {
        give(each);
        need();
        high = std::max(high, panel->minimumSizeHint().height());
    }
    give(room());
    need();
    layOutNow(panel);
    measured = state();
}

std::vector<int> TaskTextFit::state() const
{
    const QSize page = panel->minimumSizeHint();
    // the height first: check() looks at it by itself
    std::vector<int> res {page.height(), given, page.width()};
    for (const Text& text : texts) {
        if (text.widget) {
            // a blinking button's width is held for it, whichever of its two
            // texts it shows
            const int now = text.widget->minimumWidth();
            const bool held = now != text.few && now != text.whole;
            res.insert(res.end(), {text.few, held ? 0 : text.whole, now,
                                   text.widget->isVisibleTo(panel)});
        }
    }
    return res;
}

/** Gives a widget with a form that wraps the height its layout needs at the
 * width it has. A splitter asks what stands in it for one least height,
 * whatever the width, and so does a page with a fixed size policy: made narrow,
 * the rows of a pattern's directions were squeezed to a few pixels. Where all
 * above it ask by the width, it has that height and is left alone.
 */
void TaskTextFit::heighten(QWidget* holder)
{
    const QLayout* layout = holder->layout();
    if (!layout || !holder->isVisible()) {
        return;
    }
    const int needs =
        layout->hasHeightForWidth() ? layout->minimumHeightForWidth(holder->width()) : 0;
    if (!holder->property(OwnHeightKey).isValid()) {
        if (holder->height() >= needs || holder->maximumHeight() < needs) {
            return;
        }
        holder->setProperty(OwnHeightKey, holder->minimumHeight());
    }
    const int high = std::max(needs, holder->property(OwnHeightKey).toInt());
    if (holder->minimumHeight() != high) {
        holder->setMinimumHeight(high);
    }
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

void TaskTextFit::watchEdit(QLineEdit* edit)
{
    constexpr const char* watchedKey = "taskEditWatched";
    if (edit->property(watchedKey).isValid()) {
        return;
    }
    edit->setProperty(watchedKey, true);
    // as a number's
    connect(edit, &QLineEdit::editingFinished, timer, qOverload<>(&QTimer::start));
    connect(edit, &QLineEdit::textChanged, timer, [this, edit]() {
        if (!edit->hasFocus()) {
            timer->start();
        }
    });
}

void TaskTextFit::showHead(const QWidget* field)
{
    // A line edit narrower than its text shows the end the cursor is at, the
    // last one: ".04 mm" of 44.04, which reads as a value (register 953)
    auto box = qobject_cast<const QAbstractSpinBox*>(field);
    auto edit = box ? editOf(box) : const_cast<QLineEdit*>(qobject_cast<const QLineEdit*>(field));
    if (!edit || edit->hasFocus() || edit->cursorPosition() == 0) {
        return;
    }
    const Room room = textRoom(field);
    if (!room.fits()) {
        edit->setCursorPosition(0);
    }
}

void TaskTextFit::check()
{
    if (busy || !area) {
        return;
    }
    Base::StateLocker guard(busy);
    fitAdded();
    std::vector<Text> found;
    for (auto w : panel->findChildren<QWidget*>()) {
        const QVariant few = w->property(FewKey);
        if (!few.isValid()) {
            continue;
        }
        auto edit = qobject_cast<QLineEdit*>(w);
        if (edit) {
            watchEdit(edit);
            showHead(edit);
        }
        const int whole = wholeTextWidth(w, moreOfOwn(w));
        if (whole <= 0) {
            continue;
        }
        Text text {w, few.toInt(), std::max(whole, few.toInt())};
        // A style sheet gives a button its own least width as it is first shown,
        // on another tab long after fit(): 88 px for "Add"
        if (qobject_cast<QPushButton*>(w) && w->testAttribute(Qt::WA_StyleSheet) && w->isVisible()
            && !w->property(WidgetBlinker::BlinksKey).toBool() && w->minimumWidth() > text.whole
            && w->minimumWidth() == w->minimumSizeHint().width()) {
            w->setMinimumWidth(text.few);
        }
        // The text may have come after fit()
        auto label = qobject_cast<QLabel*>(w);
        constexpr int widestWhole = 250;
        if ((label && isShortName(label))
            || (text.whole <= widestWhole && w->parentWidget()->property(WholeKey).toBool())) {
            text.few = text.whole;
            if (few.toInt() != text.few && w->minimumWidth() == few.toInt()) {
                w->setMinimumWidth(text.few);
                w->setProperty(FewKey, text.few);
            }
        }
        if (w->property(WidgetBlinker::BlinksKey).toBool()) {
            const QString own = ownText(w);
            if (w->property(FewOfKey).isValid() && w->property(FewOfKey).toString() != own) {
                // what it is held at while it blinks stays, WidgetBlinker's
                const int least = leastForText(w);
                if (least > 0) {
                    text.few = least;
                    w->setProperty(FewKey, least);
                }
                w->setProperty(FewOfKey, own);
            }
            // Of the two texts it blinks between while it waits for a pick the
            // longer one: measured by the one it shows, the whole panel was
            // measured again at each blink (register 982). From the start,
            // and not from when the other one has shown: it shows half a
            // second later, and the panel took its place a second time then
            // ("Axis:" and "Selecting" of the Pad's direction, 2 px)
            const double shown = textRoom(w).takes;
            for (const QString& each : w->property(WidgetBlinker::TextsKey).toStringList()) {
                // Not `whole` and the difference on top: a label's own hint
                // counts the width it is held at, which has it already, and
                // the panel grew by it at each measure
                const double more = textWidth(w, plainText(each)) - shown;
                text.whole = std::max(text.whole, wholeTextWidth(w, more));
            }
            for (const Text& old : texts) {
                if (old.widget == w) {
                    text.whole = std::max(text.whole, old.whole);
                }
            }
        }
        if (holdsNumber(w)) {
            // A number has no short form: the panel's least width counts it
            // whole, and the names beside it give way first (register 953).
            // It does not shrink again, or a value dragged across 9.99 moved
            // the panel back and forth.
            //
            // One that is not shown is not measured, and keeps what it has.
            // Never laid out, a field has the size Qt gives a widget before
            // its first layout, 640x480, and what stands around its number
            // is asked of the style for a field that high. A style may make
            // a field's arrows as wide as its height asks, up to a quarter
            // of its width (measured on Windows 10: 16 px in a field 18
            // high, 250 in one 480 high); one whose arrows keep their width
            // says the same at any height. The Pad's three direction
            // fields, hidden with their group, were held at 279 px each for
            // good, and the dock went from 246 to 408 as soon as a direction
            // was asked for (register 1073). Shown, it is measured as it is
            // laid out
            const bool shown = w->isVisible();
            int width = shown ? text.whole : few.toInt();
            for (const Text& old : texts) {
                if (old.widget == w) {
                    width = std::max(width, old.whole);
                }
            }
            const int now = w->minimumWidth();
            if (shown && now != width
                && (now == few.toInt() || w->property(NumberKey).toInt() == now)) {
                w->setMinimumWidth(width);
                w->setProperty(NumberKey, width);
            }
            text.few = text.whole = width;
            if (auto box = qobject_cast<QAbstractSpinBox*>(w)) {
                watchNumber(box);
                showHead(box);
            }
        }
        else if (auto box = qobject_cast<QComboBox*>(w)) {
            connect(box, &QComboBox::currentTextChanged, timer, qOverload<>(&QTimer::start),
                    Qt::UniqueConnection);
        }
        for (const Text& old : texts) {
            if (old.widget != w) {
                continue;
            }
            text.from = old.from;
            // its text changed while it had the old one's width; a form's field
            // has the width of all of them
            if (old.wish == 0 && old.whole != text.whole && w->minimumWidth() == old.whole) {
                w->setMinimumWidth(text.whole);
            }
        }
        found.push_back(text);
        watch(w);
        for (QWidget* p = w->parentWidget(); p && p != panel; p = p->parentWidget()) {
            watch(p);
        }
    }
    evenFields(found);
    tellApart(found);
    for (auto box : panel->findChildren<QGroupBox*>()) {
        if (box->property(TitleKey).isValid()) {
            watch(box);
        }
    }
    texts = std::move(found);
    if (texts.empty()) {
        return;
    }
    // for a box that opens or closes with no text of these in it
    watch(panel);
    const std::vector<int> now = state();
    if (now == measured) {
        return;
    }
    if (now.size() == measured.size()
        && std::equal(now.begin() + 1, now.end(), measured.begin() + 1)) {
        // higher or lower and no text of it another: a box opened or closed
        reckonHeight();
        return;
    }
    const int leastWas = least;
    const int wholeWas = wholeMost;
    QElapsedTimer clock;
    clock.start();
    measure();
    const double took = double(clock.nsecsElapsed()) / 1e6;
    wholeMost = std::max(wholeMost, wholeNow);
    if (room() < wholeNow) {
        give(room());
        need();
        layOutNow(panel);
    }
    measured = state();
    FC_LOG("task texts: least " << least << " whole " << wholeNow << " most " << wholeMost
                                << " room " << room() << " given " << given << ", " << texts.size()
                                << " texts measured in " << took << " ms");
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
        case QEvent::Show:
            if (watched->property(WrapsKey).isValid()) {
                heighten(static_cast<QWidget*>(watched));
            }
            break;
        case QEvent::Resize:
            if (watched->property(WrapsKey).isValid()) {
                heighten(static_cast<QWidget*>(watched));
            }
            if (area && watched == area->viewport() && !busy) {
                giveForRoom();
            }
            else if ((qobject_cast<QAbstractSpinBox*>(watched) || qobject_cast<QLineEdit*>(watched))
                     && !busy) {
                timer->start();  // its edit has the new size after this event
            }
            break;
        case QEvent::StyleChange:
        case QEvent::FontChange:
#if QT_VERSION >= QT_VERSION_CHECK(6, 6, 0)
        case QEvent::DevicePixelRatioChange:
#endif
            if (watched->property(LostKey).isValid()) {
                watched->setProperty(LostKey, QVariant());
            }
            break;
        case QEvent::DynamicPropertyChange:
            // One of its texts begins or ends to blink: measured now, not
            // when its other text first shows
            if (!busy
                && static_cast<QDynamicPropertyChangeEvent*>(event)->propertyName()
                    == WidgetBlinker::TextsKey) {
                timer->start();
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
    if (widget->property(TitleKey).isValid()) {
        auto box = static_cast<QGroupBox*>(widget);
        const Room room = titleRoom(box);
        if (room.fits()) {
            return false;
        }
        QStyleOptionGroupBox opt = boxOption(box);
        opt.text = shortened(box, opt.text, room.has, Qt::TextShowMnemonic);
        QStylePainter(box).drawComplexControl(QStyle::CC_GroupBox, opt);
        return true;
    }
    if (!widget->property(FewKey).isValid() || qobject_cast<ElideCheckBox*>(widget)
        || qobject_cast<ElideLabel*>(widget) || qobject_cast<QAbstractSpinBox*>(widget)
        || qobject_cast<QLineEdit*>(widget)) {
        return false;  // the first two do it themselves; a number: showHead()
    }
    const Room room = textRoom(widget);
    if (room.fits()) {
        return false;
    }
    if (auto choice = qobject_cast<QComboBox*>(widget)) {
        // Qt ends a choice's text wherever its room does, within a letter; one
        // that can be typed in is a line edit
        if (choice->isEditable()) {
            return false;
        }
        QStyleOptionComboBox opt = choiceOption(choice);
        opt.currentText = shortened(choice, opt.currentText, room.has, 0);
        QStylePainter painter(choice);
        painter.setPen(choice->palette().color(QPalette::Text));
        painter.drawComplexControl(QStyle::CC_ComboBox, opt);
        painter.drawControl(QStyle::CE_ComboBoxLabel, opt);
        return true;
    }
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
        painter.drawItemText(
            rect,
            static_cast<int>((label->alignment() & Qt::AlignVertical_Mask) | Qt::AlignLeft),
            label->palette(),
            label->isEnabled(),
            shortened(label, labelText(label), room.has, 0),
            label->foregroundRole());
        return true;
    }
    Drawn drawn;
    drawnAs(widget, drawn);
    drawn.opt.text = shortened(widget, drawn.opt.text, room.has, Qt::TextShowMnemonic);
    QStylePainter(widget).drawControl(drawn.control, drawn.opt);
    return true;
}

bool TaskTextFit::showsCut(const QWidget* widget)
{
    if (widget && widget->property(TitleKey).isValid()) {
        return !titleRoom(static_cast<const QGroupBox*>(widget)).fits();
    }
    if (!widget || !widget->property(FewKey).isValid()) {
        return false;
    }
    const Room room = textRoom(widget);
    return !room.fits();
}

bool TaskTextFit::showWholeTip(QWidget* widget, QHelpEvent* event)
{
    if (!showsCut(widget)) {
        return false;
    }
    auto label = qobject_cast<QLabel*>(widget);
    auto number = qobject_cast<QAbstractSpinBox*>(widget);
    auto choice = qobject_cast<QComboBox*>(widget);
    auto edit = qobject_cast<QLineEdit*>(widget);
    auto box = qobject_cast<QGroupBox*>(widget);
    if (box) {
        // over the title only: what is in the box has tool tips of its own
        const QStyleOptionGroupBox opt = boxOption(box);
        const QRect title =
            box->style()->subControlRect(QStyle::CC_GroupBox, &opt, QStyle::SC_GroupBoxLabel, box);
        if (event->pos().y() > title.bottom()) {
            return false;
        }
    }
    const QString whole = box  ? plainText(box->title())
        : label                ? labelText(label)
        : number                ? number->text()
        : choice                ? choice->currentText()
        : edit                  ? edit->displayText()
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
