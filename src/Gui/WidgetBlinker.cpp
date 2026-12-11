// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>

#include <QAbstractButton>
#include <QLabel>
#include <QLineEdit>
#include <QTimerEvent>
#include <QVariant>
#include <QWidget>

#include "WidgetBlinker.h"

using namespace Gui;

WidgetBlinker::WidgetBlinker(QObject* parent)
    : QObject(parent)
{}

void WidgetBlinker::add(QWidget* widget, const QString& altText)
{
    QString text;
    if (auto w = qobject_cast<QLineEdit*>(widget)) {
        text = w->placeholderText();
    }
    else if (auto w = qobject_cast<QLabel*>(widget)) {
        text = w->text();
    }
    else if (auto w = qobject_cast<QAbstractButton*>(widget)) {
        text = w->text();
    }
    else {
        return;
    }
    const bool added = !widgets.count(widget);
    auto& info = widgets[widget];
    if (added) {
        info.minWidth = widget->minimumWidth();
    }
    info.widget = widget;
    info.text = text;
    info.altText = altText;
    if (timerId == 0) {
        timerId = startTimer(500);
    }
}

void WidgetBlinker::Info::setText(const QString& text)
{
    if (auto w = qobject_cast<QLineEdit*>(widget)) {
        w->setPlaceholderText(text);
    }
    else if (auto w = qobject_cast<QLabel*>(widget)) {
        w->setText(text);
    }
    else if (auto w = qobject_cast<QAbstractButton*>(widget)) {
        int width = w->width();
        w->setText(text);
        w->setMinimumWidth(std::max(width, w->sizeHint().width()));
    }
}

void WidgetBlinker::remove(QWidget* widget)
{
    auto it = widgets.find(widget);
    if (it != widgets.end()) {
        it->second.setText(it->second.text);
        // the width held while it blinked let go: its own, or the one
        // fitTaskWidgets() gave it meanwhile
        if (auto w = it->second.widget.data()) {
            QVariant fitted = w->property("fitMinWidth");
            w->setMinimumWidth(fitted.isValid() ? fitted.toInt() : it->second.minWidth);
        }
        widgets.erase(it);
    }
}

bool WidgetBlinker::contains(QWidget* widget) const
{
    return widgets.count(widget) != 0;
}

void WidgetBlinker::timerEvent(QTimerEvent* ev)
{
    if (ev->timerId() == timerId) {
        for (auto& v : widgets) {
            v.second.setText(blink ? v.second.altText : v.second.text);
        }
        blink = !blink;
    }
}

#include "moc_WidgetBlinker.cpp"  // NOLINT
