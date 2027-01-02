// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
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
#include <QApplication>
#include <QFrame>
#include <QHBoxLayout>
#include <QLabel>
#include <QPainter>
#include <QPainterPath>
#include <QVBoxLayout>
#endif

#include <algorithm>
#include <cmath>
#include <cstring>
#include <memory>
#include <vector>

#include <Gui/MainWindowParams.h>
#include <Gui/NavigationStyle.h>
#include <Gui/ThemeParams.h>

#include "MouseStyleWidget.h"
#include "WrappedLabel.h"

using namespace StartGui;

namespace
{

/** What a movement of the view takes. The buttons: L, M, R held, W the wheel turned. */
struct Press
{
    const char* buttons;
    Qt::KeyboardModifiers keys;
};

struct StylePresses
{
    const char* style;
    std::array<Press, 3> presses;  // turn, move, zoom
};

// The first way the style's own sentence names, UserNavigationStyle::mouseButtons().
// tests/gui/start-page-mouse-styles.py holds each against the sentence, and against what
// the view does.
const StylePresses stylePresses[] = {
    {"Gui::BlenderNavigationStyle",
     {{{"M", Qt::NoModifier}, {"M", Qt::ShiftModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::CADNavigationStyle",
     {{{"ML", Qt::NoModifier}, {"M", Qt::NoModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::GestureNavigationStyle",
     {{{"L", Qt::NoModifier}, {"R", Qt::NoModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::InventorNavigationStyle",
     {{{"L", Qt::NoModifier}, {"M", Qt::NoModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::MayaGestureNavigationStyle",
     {{{"L", Qt::AltModifier}, {"M", Qt::AltModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::OpenCascadeNavigationStyle",
     {{{"R", Qt::ControlModifier}, {"M", Qt::ControlModifier}, {"L", Qt::ControlModifier}}}},
    {"Gui::OpenSCADNavigationStyle",
     {{{"L", Qt::NoModifier}, {"R", Qt::NoModifier}, {"M", Qt::NoModifier}}}},
    {"Gui::RevitNavigationStyle",
     {{{"M", Qt::ShiftModifier}, {"M", Qt::NoModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::SolidWorksNavigationStyle",
     {{{"M", Qt::NoModifier}, {"M", Qt::ControlModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::TinkerCADNavigationStyle",
     {{{"R", Qt::NoModifier}, {"M", Qt::NoModifier}, {"W", Qt::NoModifier}}}},
    {"Gui::TouchpadNavigationStyle",
     {{{"", Qt::AltModifier},
       {"", Qt::ShiftModifier},
       {"", Qt::ControlModifier | Qt::ShiftModifier}}}},
};

const std::array<Gui::NavigationStyle::ViewerMode, 3> movements {Gui::NavigationStyle::DRAGGING,
                                                                 Gui::NavigationStyle::PANNING,
                                                                 Gui::NavigationStyle::ZOOMING};

QStringList keyNames(Qt::KeyboardModifiers keys)
{
    QStringList names;
#ifdef FC_OS_MACOSX
    if (keys & Qt::ControlModifier) {
        names << QString(QChar(0x2318));
    }
    if (keys & Qt::ShiftModifier) {
        names << QString(QChar(0x21e7));
    }
    if (keys & Qt::AltModifier) {
        names << QString(QChar(0x2325));
    }
#else
    // As the status bar's hints call them
    const auto name = [](const char* key) {
        return QCoreApplication::translate("Gui::InputHintWidget", key);
    };
    if (keys & Qt::ControlModifier) {
        names << name("Ctrl");
    }
    if (keys & Qt::ShiftModifier) {
        names << QStringLiteral("Shift");
    }
    if (keys & Qt::AltModifier) {
        names << name("Alt");
    }
#endif
    return names;
}

// The theme's, as OverlayDragFrame::accentColor() finds it: a style sheet has it as a
// parameter and not in the palette
QColor accentColor(const QWidget* widget)
{
    if (!Gui::MainWindowParams::getStyleSheet().empty()) {
        const unsigned long packed = Gui::ThemeParams::getThemeAccentColor1();
        return {int((packed >> 24) & 0xff), int((packed >> 16) & 0xff), int((packed >> 8) & 0xff)};
    }
    return widget->palette().color(QPalette::Highlight);
}

/** The style's sentence for a movement, in the user's language. A style without
 * translations of its own borrows them from another that says the same.
 */
QString sentence(const Base::Type& style, const char* source)
{
    const QString english = QString::fromUtf8(source);
    QString text = QCoreApplication::translate(style.getName(), source);
    if (text == english) {
        std::vector<Base::Type> styles;
        Base::Type::getAllDerivedFrom(Gui::UserNavigationStyle::getClassTypeId(), styles);
        for (const auto& other : styles) {
            const QString borrowed = QCoreApplication::translate(other.getName(), source);
            if (borrowed != english) {
                text = borrowed;
                break;
            }
        }
    }
    // They are written for a label that takes && for &, and one has || for "or"
    text.replace(QLatin1String("&&"), QLatin1String("&"));
    text.replace(QLatin1String("||"), QLatin1String("/"));
    text.replace(QLatin1Char('\n'), QLatin1Char(' '));
    return text.simplified();
}

/** A heading of this page, or, in a language that has no translation of it yet, the word
 * the preferences' page on the mouse buttons has.
 */
QString heading(const QString& translated, const char* source, const char* preferences)
{
    if (translated == QLatin1String(source)) {
        QString word = QCoreApplication::translate("Gui::Dialog::MouseButtons", preferences);
        if (word != QLatin1String(preferences)) {
            while (word.endsWith(QLatin1Char(':')) || word.endsWith(QLatin1Char(' '))) {
                word.chop(1);
            }
            return word;
        }
    }
    return translated;
}

}  // namespace

namespace StartGui
{

class MouseDrawing: public QWidget
{
public:
    explicit MouseDrawing(QWidget* parent)
        : QWidget(parent)
    {
        setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Fixed);
    }

    void setPress(const Press* press)
    {
        _buttons = press ? QString::fromLatin1(press->buttons) : QString();
        _keys = press ? keyNames(press->keys) : QStringList();
        // What is drawn, for who cannot see it, and for the test
        setProperty("buttons", _buttons);
        setProperty("keys", press ? int(press->keys) : 0);
        setVisible(press != nullptr);
        updateGeometry();
        update();
    }

    QSize sizeHint() const override
    {
        return {int(std::ceil(totalWidth())) + 2, int(std::ceil(mouseHeight() + 2 * Margin))};
    }

    QSize minimumSizeHint() const override
    {
        return sizeHint();
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override
    {
        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);
        const QColor ink = palette().color(QPalette::WindowText);
        const QColor accent = accentColor(this);

        qreal x = (width() - totalWidth()) / 2;
        for (int i = 0; i < _keys.size(); ++i) {
            if (i > 0) {
                drawPlus(painter, x, ink);
                x += plusWidth();
            }
            const QRectF cap(x, (height() - keyHeight()) / 2, keyWidth(_keys[i]), keyHeight());
            painter.setPen(QPen(ink, Line));
            painter.setBrush(accent);
            painter.drawRoundedRect(cap, 4, 4);
            painter.setPen(accent.lightnessF() > 0.6 ? Qt::black : Qt::white);
            painter.drawText(cap, Qt::AlignCenter, _keys[i]);
            x += cap.width();
        }
        if (_buttons.isEmpty()) {
            return;
        }
        if (!_keys.isEmpty()) {
            drawPlus(painter, x, ink);
            x += plusWidth();
        }
        drawMouse(painter, QRectF(x, Margin, mouseWidth(), mouseHeight()), ink, accent);
    }

private:
    static constexpr qreal Margin = 4;
    static constexpr qreal Line = 1.6;

    // In the font's measure, so that the drawing grows with the text
    qreal unit() const
    {
        return fontMetrics().height();
    }
    qreal mouseWidth() const
    {
        return 3.0 * unit();
    }
    qreal mouseHeight() const
    {
        return 4.5 * unit();
    }
    qreal arrowWidth() const
    {
        return unit();
    }
    qreal keyHeight() const
    {
        return 1.6 * unit();
    }
    qreal keyWidth(const QString& name) const
    {
        return std::max(keyHeight(), fontMetrics().horizontalAdvance(name) + unit());
    }
    qreal plusWidth() const
    {
        return 1.2 * unit();
    }
    qreal totalWidth() const
    {
        qreal width = 0;
        for (const auto& key : _keys) {
            width += keyWidth(key);
        }
        int parts = int(_keys.size());
        if (!_buttons.isEmpty()) {
            width += mouseWidth();
            ++parts;
        }
        if (_buttons.contains(QLatin1Char('W'))) {
            width += 2 * arrowWidth();  // on both sides, for the mouse to stay in the middle
        }
        return width + std::max(0, parts - 1) * plusWidth();
    }

    void drawPlus(QPainter& painter, qreal x, const QColor& ink) const
    {
        painter.setPen(ink);
        painter.drawText(QRectF(x, 0, plusWidth(), height()), Qt::AlignCenter, QStringLiteral("+"));
    }

    void drawMouse(QPainter& painter, QRectF body, const QColor& ink, const QColor& accent) const
    {
        const bool turned = _buttons.contains(QLatin1Char('W'));
        if (turned) {
            body.translate(arrowWidth(), 0);
        }
        const qreal split = body.top() + 0.4 * body.height();
        QPainterPath outline;
        outline.addRoundedRect(body, 0.46 * body.width(), 0.46 * body.width());
        QRectF wheel(0, 0, 0.24 * body.width(), 0.28 * body.height());
        wheel.moveCenter(QPointF(body.center().x(), (body.top() + split) / 2));
        QPainterPath wheelOutline;
        wheelOutline.addRoundedRect(wheel, wheel.width() / 2, wheel.width() / 2);

        // around the wheel: where it is not pressed the page is seen through it, whose
        // color a theme's style sheet sets and no palette has
        painter.save();
        QPainterPath around;
        around.addRect(QRectF(rect()));
        painter.setClipPath(around.subtracted(wheelOutline));

        const auto fillButton = [&](QLatin1Char button, qreal left) {
            if (_buttons.contains(button)) {
                QPainterPath half;
                half.addRect(QRectF(left, body.top(), body.width() / 2, split - body.top()));
                painter.fillPath(outline.intersected(half), accent);
            }
        };
        fillButton(QLatin1Char('L'), body.left());
        fillButton(QLatin1Char('R'), body.center().x());

        painter.setPen(QPen(ink, Line));
        painter.setBrush(Qt::NoBrush);
        painter.drawPath(outline);
        painter.drawLine(QPointF(body.left(), split), QPointF(body.right(), split));
        painter.drawLine(QPointF(body.center().x(), body.top()), QPointF(body.center().x(), split));
        painter.restore();

        painter.setPen(QPen(ink, Line));
        const bool lit = turned || _buttons.contains(QLatin1Char('M'));
        painter.setBrush(lit ? QBrush(accent) : QBrush(Qt::NoBrush));
        painter.drawPath(wheelOutline);

        if (turned) {
            const qreal x = body.right() + 0.6 * arrowWidth();
            const qreal head = 0.3 * arrowWidth();
            painter.setPen(QPen(accent, 1.3 * Line));
            painter.drawLine(QPointF(x, body.top()), QPointF(x, split));
            for (const auto& [tip, back] : {std::pair(body.top(), head), std::pair(split, -head)}) {
                painter.drawLine(QPointF(x, tip), QPointF(x - head, tip + back));
                painter.drawLine(QPointF(x, tip), QPointF(x + head, tip + back));
            }
        }
    }

    QString _buttons;
    QStringList _keys;
};

}  // namespace StartGui

MouseStyleWidget::MouseStyleWidget(QWidget* parent)
    : QFrame(parent)
{
    setObjectName(QLatin1String("MouseStyleWidget"));
    setFrameShape(QFrame::StyledPanel);
    auto row = new QHBoxLayout(this);
    row->setSpacing(24);
    const std::array<const char*, 3> names {"Turn", "Move", "Zoom"};
    for (std::size_t i = 0; i < _columns.size(); ++i) {
        auto& column = _columns[i];
        const QString name = QLatin1String(names[i]);
        column.title = new QLabel(this);
        column.title->setAlignment(Qt::AlignCenter);
        column.drawing = new MouseDrawing(this);
        column.drawing->setObjectName(QLatin1String("mouseDrawing") + name);
        column.text = new QLabel(this);
        column.text->setObjectName(QLatin1String("mouseText") + name);
        column.text->setTextFormat(Qt::PlainText);
        column.text->setAlignment(Qt::AlignHCenter | Qt::AlignTop);
        column.text->setWordWrap(true);

        auto stack = new QVBoxLayout;
        stack->addWidget(column.title);
        stack->addWidget(column.drawing);
        stack->addWidget(column.text);
        stack->addStretch();
        row->addLayout(stack, 1);
    }
}

void MouseStyleWidget::setStyle(Base::Type navigationStyle)
{
    _navigationStyle = navigationStyle;
    const StylePresses* drawn = nullptr;
    for (const auto& style : stylePresses) {
        if (std::strcmp(style.style, navigationStyle.getName()) == 0) {
            drawn = &style;
        }
    }
    for (std::size_t i = 0; i < _columns.size(); ++i) {
        _columns[i].drawing->setPress(drawn ? &drawn->presses[i] : nullptr);
    }
    retranslateUi();
}

void MouseStyleWidget::retranslateUi()
{
    const std::array<QString, 3> headings {
        heading(tr("Turn the view"), "Turn the view", "Rotation:"),
        heading(tr("Move the view"), "Move the view", "Panning:"),
        heading(tr("Zoom"), "Zoom", "Zooming:")};

    std::unique_ptr<Gui::UserNavigationStyle> style;
    if (_navigationStyle.isDerivedFrom(Gui::UserNavigationStyle::getClassTypeId())) {
        style.reset(static_cast<Gui::UserNavigationStyle*>(_navigationStyle.createInstance()));
    }
    for (std::size_t i = 0; i < _columns.size(); ++i) {
        _columns[i].title->setText(QLatin1String("<h3>") + headings[i].toHtmlEscaped()
                                   + QLatin1String("</h3>"));
        _columns[i].text->setText(
            style ? sentence(_navigationStyle, style->mouseButtons(movements[i])) : QString());
    }
    fitText();
}

void MouseStyleWidget::resizeEvent(QResizeEvent* event)
{
    QFrame::resizeEvent(event);
    fitText();
}

void MouseStyleWidget::changeEvent(QEvent* event)
{
    QFrame::changeEvent(event);
    if (event->type() == QEvent::FontChange || event->type() == QEvent::StyleChange) {
        fitText();
    }
}

int MouseStyleWidget::columnWidth() const
{
    int width = 0;
    for (const auto& column : _columns) {
        width = std::max({width,
                          column.title->minimumSizeHint().width(),
                          column.drawing->minimumSizeHint().width(),
                          column.text->minimumSizeHint().width()});
    }
    return width;
}

QSize MouseStyleWidget::minimumSizeHint() const
{
    const QMargins margins = layout()->contentsMargins();
    return {columnWidth() + margins.left() + margins.right() + 2 * frameWidth(),
            QFrame::minimumSizeHint().height()};
}

// A scroll area asks for the least size and not for the height at a width, which would cut
// a sentence that wraps: the height it takes is made its least one.
void MouseStyleWidget::fitText()
{
    const QMargins margins = layout()->contentsMargins();
    const int room = contentsRect().width() - margins.left() - margins.right();
    if (room <= 0) {
        return;
    }
    const int third = (room - 2 * layout()->spacing()) / int(_columns.size());
    const bool beside = third >= columnWidth();
    const auto direction = beside ? QBoxLayout::LeftToRight : QBoxLayout::TopToBottom;
    auto row = static_cast<QBoxLayout*>(layout());
    if (row->direction() != direction) {
        row->setDirection(direction);
    }
    const int width = beside ? third : room;
    int height = 0;
    for (const auto& column : _columns) {
        height = std::max(height, WrappedLabel::heightAt(column.text, width));
    }
    for (const auto& column : _columns) {
        column.text->setMinimumHeight(height);
    }
}
