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
# include <QCoreApplication>
# include <QElapsedTimer>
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
# include <QStyleOptionButton>
# include <QStyleOptionComboBox>
# include <QStyleOptionFrame>
# include <QStyleOptionSpinBox>
# include <QStylePainter>
# include <QTimer>
# include <QToolTip>
#endif

#include <cmath>
#include <limits>
#include <set>

#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/ElideCheckBox.h>
#include <Gui/ElideLabel.h>
#include <Gui/WidgetBlinker.h>

#include "TaskTextFit.h"

FC_LOG_LEVEL_INIT("TaskView", true, true)

using namespace Gui::TaskView;

namespace
{

/// fitTaskWidgets()'s few letters
constexpr const char* FewKey = "fitMinWidth";
/// The least width a number field has from here, that of its value
constexpr const char* NumberKey = "taskNumberWidth";
/// What lostByStyle() found for a button, until its look changes
constexpr const char* LostKey = "taskTextLost";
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
    Drawn drawn;
    if (!drawnAs(widget, drawn) || drawn.opt.text.isEmpty()) {
        return {};
    }
    const QRect contents = widget->style()->subElementRect(drawn.contents, &drawn.opt, widget);
    return {contents.width() - iconRoom(drawn.opt) - lostByStyle(widget, drawn),
            textWidth(widget, plainText(drawn.opt.text))};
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
    for (auto layout : panel->findChildren<QLayout*>()) {
        layout->invalidate();
    }
    // And every widget above a text, each once: not the layouts' own alone. A
    // splitter has none, and what it asked was kept in the layout it stands
    // in: a pattern's panel had its whole width for its least one
    std::set<QWidget*> told;
    for (const Text& text : texts) {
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
        if (w->property(WidgetBlinker::BlinksKey).toBool()) {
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
        if (auto box = qobject_cast<QAbstractSpinBox*>(w)) {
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
            watchNumber(box);
            showHead(box);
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
            // its text changed while it had the old one's width
            if (old.whole != text.whole && w->minimumWidth() == old.whole) {
                w->setMinimumWidth(text.whole);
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
        case QEvent::Resize:
            if (area && watched == area->viewport() && !busy) {
                giveForRoom();
            }
            else if (qobject_cast<QAbstractSpinBox*>(watched) && !busy) {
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
    if (!widget->property(FewKey).isValid() || qobject_cast<ElideCheckBox*>(widget)
        || qobject_cast<ElideLabel*>(widget) || qobject_cast<QAbstractSpinBox*>(widget)
        || qobject_cast<QComboBox*>(widget)) {
        return false;  // the first two do it themselves; a number: showHead()
    }
    const Room room = textRoom(widget);
    if (room.fits()) {
        return false;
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
