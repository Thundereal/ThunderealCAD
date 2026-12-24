// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#include <algorithm>

#include <QApplication>
#include <QBoxLayout>
#include <QCoreApplication>
#include <QEvent>
#include <QFrame>
#include <QGridLayout>
#include <QLabel>
#include <QResizeEvent>
#include <QScreen>
#include <QTimer>
#include <QToolButton>

#include "ControlRow.h"

using namespace Gui;

namespace
{
//! set on a control the row hid for want of room (tests read it)
const char* OverflowProperty = "controlRowOverflow";

//! a label of the control after it
bool isCaption(const QWidget* w)
{
    return qobject_cast<const QLabel*>(w) && !w->property(ControlRow::AloneProperty).toBool();
}
}  // namespace

const char* ControlRow::AloneProperty = "controlRowAlone";

ControlRow::ControlRow(QWidget* parent)
    : QWidget(parent)
{
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
}

ControlRow::~ControlRow()
{
    if (popup) {
        popup->removeEventFilter(this);
        delete popup;
    }
}

void ControlRow::setWidget(QWidget* widget)
{
    inner = widget;
    inner->setParent(this);
    // The layout keeps its own constraint, the widget held at least as wide
    // as what it shows: what has no room is hidden, so that is never wider
    // than the row
    inner->installEventFilter(this);
    for (auto child : inner->findChildren<QWidget*>(QString(), Qt::FindDirectChildrenOnly)) {
        watch(child);
    }
    // after the controls in the tab order
    more = new QToolButton(this);
    more->setObjectName(QStringLiteral("ControlRowMore"));
    // text, not the style's extension icon: the Light theme draws that
    // one blank
    more->setText(QStringLiteral(">>"));
    more->setToolButtonStyle(Qt::ToolButtonTextOnly);
    more->setAutoRaise(true);
    more->setFocusPolicy(Qt::TabFocus);
    markMore();
    more->hide();
    QObject::connect(more, &QToolButton::clicked, this, [this] { openPopup(); });
    inner->show();
    scheduleRelayout();
}

void ControlRow::watch(QWidget* child)
{
    child->installEventFilter(this);
    if (child->isHidden()) {
        ownerHidden.insert(child);
    }
}

void ControlRow::tellWhenOn(QAbstractButton* control, const QString& says)
{
    told = control;
    toldText = says;
    QObject::connect(control, &QAbstractButton::toggled, this, [this] { markMore(); });
    markMore();
}

void ControlRow::markMore()
{
    if (!more) {
        return;
    }
    const bool on = told && told->isChecked()
        && std::find(overflowed.begin(), overflowed.end(), told.data()) != overflowed.end();
    QString tip = QCoreApplication::translate("Gui::ControlRow",
                                              "The controls this row has no room for");
    if (on) {
        tip = toldText + QLatin1Char('\n') + tip;
    }
    more->setToolTip(tip);
    more->setAccessibleName(tip);
    // Checkable only while it tells: a click on it opens the popup, and would
    // toggle it too -- openPopup() and closePopup() set it right again
    more->setCheckable(on);
    more->setChecked(on);
}

int ControlRow::rowHeight() const
{
    if (!inner || !inner->layout()) {
        return 0;
    }
    // As high as the row's controls laid out, those it hid among them: the
    // height does not change with what fits. The inner widget's own size
    // hint is the measure (register 651): besides the controls it has the
    // layout's margins and, on macOS, the room the style keeps around a
    // layout for its controls' focus rings and shadows -- 6 px a row the
    // sum of the controls' heights left out, so the row stood shorter than
    // its controls. A control the row hid is not in that hint: where one
    // laid out is taller than every one shown, the row grows by the
    // difference. Each control's height is the layout's, kept from when it
    // was last shown (a hidden one measures 0 there), else its own.
    auto lay = inner->layout();
    int shown = 0;
    int hidden = 0;
    for (int i = 0; i < lay->count(); ++i) {
        auto item = lay->itemAt(i);
        auto w = item->widget();
        if (w && ownerHidden.count(w)) {
            continue;
        }
        if (!w || !w->isHidden()) {
            const int at = item->sizeHint().height();
            if (w && at > 0)
                layoutHeights[w] = at;
            shown = std::max(shown, at);
        }
        else {
            auto known = layoutHeights.find(w);
            hidden = std::max(hidden, known != layoutHeights.end() ? known->second
                                                                   : w->sizeHint().height());
        }
    }
    return inner->sizeHint().height() + std::max(0, hidden - shown);
}

QSize ControlRow::sizeHint() const
{
    if (!inner) {
        return {0, 0};
    }
    // the width of every control, as when they were laid out flat
    int w = inner->layout() ? inner->layout()->sizeHint().width() : inner->sizeHint().width();
    for (const auto& hidden : overflowed) {
        if (hidden) {
            w += hidden->sizeHint().width();
            if (shrinks && inner->layout()) {
                w += std::max(0, inner->layout()->spacing());
            }
        }
    }
    return {w, rowHeight()};
}

QSize ControlRow::minimumSizeHint() const
{
    return {80, rowHeight()};
}

void ControlRow::resizeEvent(QResizeEvent* event)
{
    QWidget::resizeEvent(event);
    relayout();
}

bool ControlRow::eventFilter(QObject* watched, QEvent* event)
{
    if (watched == popup) {
        if (event->type() == QEvent::Hide) {
            // closed from the keyboard (Escape), the focus is in it: given
            // back to the button, the controls it held being hidden again --
            // told now, the focus having moved on when the popup is undone
            QWidget* focus = QApplication::focusWidget();
            focusWasIn = !focus || focus == more || focus == popup || popup->isAncestorOf(focus);
            // after the event, not inside the popup's own hiding
            QTimer::singleShot(0, this, [this] { closePopup(); });
        }
        return false;
    }
    if (watched == inner) {
        switch (event->type()) {
            case QEvent::ChildAdded: {
                auto child = qobject_cast<QWidget*>(static_cast<QChildEvent*>(event)->child());
                if (child && child != more) {
                    watch(child);
                }
                break;
            }
            case QEvent::LayoutRequest:
                if (!busy) {
                    scheduleRelayout();
                }
                break;
            default:
                break;
        }
        return false;
    }
    if (busy || !moved.empty()) {
        // the row's own showing and hiding, or the popup's
        return false;
    }
    auto w = qobject_cast<QWidget*>(watched);
    if (!w || w->parentWidget() != inner) {
        return false;
    }
    if (event->type() == QEvent::HideToParent) {
        ownerHidden.insert(w);
        scheduleRelayout();
    }
    else if (event->type() == QEvent::ShowToParent) {
        ownerHidden.erase(w);
        scheduleRelayout();
    }
    return false;
}

void ControlRow::scheduleRelayout()
{
    if (pending) {
        return;
    }
    pending = true;
    QTimer::singleShot(0, this, [this] {
        pending = false;
        relayout();
    });
}

void ControlRow::relayout()
{
    if (!inner || !more || busy || !moved.empty()) {
        return;
    }
    auto lay = inner->layout();
    if (!lay) {
        place();
        return;
    }
    busy = true;
    // everything its owner shows, back in the row
    for (auto& w : overflowed) {
        if (w) {
            w->setProperty(OverflowProperty, QVariant());
            w->setVisible(true);
        }
    }
    overflowed.clear();
    lay->invalidate();
    const int full = shrinks ? lay->minimumSize().width() : lay->sizeHint().width();
    const int room = width();
    if (full <= room) {
        more->hide();
        markMore();
        busy = false;
        place();
        updateGeometry();
        return;
    }
    // laid out at full width, to see where each control ends
    const int h = rowHeight();
    lay->setGeometry(QRect(0, 0, full, h));
    const int fits = room - more->sizeHint().width();
    std::vector<QWidget*> order;
    for (int i = 0; i < lay->count(); ++i) {
        auto w = lay->itemAt(i)->widget();
        if (w && !w->isHidden()) {
            order.push_back(w);
        }
    }
    size_t cut = order.size();
    for (size_t i = 0; i < order.size(); ++i) {
        if (order[i]->geometry().right() >= fits) {
            cut = i;
            break;
        }
    }
    // a label goes with the control after it
    while (cut > 0 && cut < order.size() && isCaption(order[cut - 1])) {
        --cut;
    }
    for (size_t i = cut; i < order.size(); ++i) {
        order[i]->setProperty(OverflowProperty, true);
        order[i]->setVisible(false);
        overflowed.emplace_back(order[i]);
    }
    // The layout keeps some room past its last control (macOS: 9 px): by its
    // own reckoning, one more goes while what is left is wider than the row
    while (shrinks && cut > 0) {
        lay->invalidate();
        if (lay->minimumSize().width() <= fits) {
            break;
        }
        do {
            --cut;
            order[cut]->setProperty(OverflowProperty, true);
            order[cut]->setVisible(false);
            overflowed.insert(overflowed.begin(), order[cut]);
        } while (cut > 0 && isCaption(order[cut - 1]));
    }
    more->setVisible(!overflowed.empty());
    markMore();
    busy = false;
    place();
    updateGeometry();
}

void ControlRow::place()
{
    if (!inner) {
        return;
    }
    const int h = height();
    int w = width();
    if (more && more->isVisible()) {
        const int mw = more->sizeHint().width();
        w -= mw;
        more->setGeometry(w, 0, mw, h);
    }
    inner->setGeometry(0, 0, std::max(0, w), h);
    if (auto lay = inner->layout()) {
        lay->setGeometry(inner->rect());
    }
}

void ControlRow::openPopup()
{
    if (overflowed.empty() || popup) {
        return;
    }
    auto box = qobject_cast<QBoxLayout*>(inner->layout());
    if (!box) {
        return;
    }
    popup = new QFrame(this, Qt::Popup);
    popup->setObjectName(QStringLiteral("ControlRowPopup"));
    popup->setFrameShape(QFrame::StyledPanel);
    // The ground the themes' sheet gives a popup: a window of its own, it gets
    // none from the panel, and stood on the system's, light under white text
    popup->setProperty("class", QStringLiteral("popup"));
    auto grid = new QGridLayout(popup);
    grid->setContentsMargins(6, 6, 6, 6);
    grid->setSpacing(4);
    // where each stood, then out of the row
    busy = true;
    for (auto& w : overflowed) {
        if (w) {
            moved.push_back({w, box->indexOf(w)});
        }
    }
    for (auto& m : moved) {
        box->removeWidget(m.widget);
    }
    int r = 0;
    for (size_t i = 0; i < moved.size(); ++i) {
        QWidget* w = moved[i].widget;
        if (isCaption(w) && i + 1 < moved.size() && !isCaption(moved[i + 1].widget)) {
            grid->addWidget(w, r, 0);
            grid->addWidget(moved[i + 1].widget, r, 1);
            ++i;
        }
        else {
            grid->addWidget(w, r, 0, 1, 2);
        }
        ++r;
    }
    for (auto& m : moved) {
        m.widget->setProperty(OverflowProperty, QVariant());
        m.widget->setVisible(true);
    }
    busy = false;
    popup->installEventFilter(this);
    markMore();
    popup->adjustSize();
    // below the button, its right edge on the button's, kept on the screen
    QPoint at = more->mapToGlobal(QPoint(more->width() - popup->width(), more->height()));
    if (QScreen* screen = more->screen()) {
        const QRect avail = screen->availableGeometry();
        if (at.y() + popup->height() > avail.bottom()) {
            at.setY(more->mapToGlobal(QPoint(0, 0)).y() - popup->height());
        }
        at.setX(std::clamp(at.x(), avail.left(), std::max(avail.left(),
                                                          avail.right() - popup->width())));
    }
    popup->move(at);
    popup->show();
    for (auto& m : moved) {
        if (m.widget->isEnabled() && (m.widget->focusPolicy() & Qt::TabFocus)) {
            m.widget->setFocus(Qt::PopupFocusReason);
            break;
        }
    }
}

void ControlRow::closePopup()
{
    if (moved.empty()) {
        return;
    }
    auto box = qobject_cast<QBoxLayout*>(inner->layout());
    busy = true;
    std::sort(moved.begin(), moved.end(),
              [](const Moved& a, const Moved& b) { return a.index < b.index; });
    for (auto& m : moved) {
        if (m.widget && box) {
            box->insertWidget(m.index, m.widget);
            // reparented, hidden: shown, for the row to measure them again
            m.widget->setVisible(true);
        }
    }
    moved.clear();
    busy = false;
    if (popup) {
        popup->removeEventFilter(this);
        popup->deleteLater();
        popup = nullptr;
    }
    // the controls back where they were, and hidden again what has no room
    overflowed.clear();
    relayout();
    if (focusWasIn) {
        // after Qt has given the window its focus back
        QTimer::singleShot(0, more, [button = more] {
            if (button->isVisible()) {
                button->setFocus(Qt::PopupFocusReason);
            }
        });
    }
    focusWasIn = false;
}
