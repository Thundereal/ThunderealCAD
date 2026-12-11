// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>
#include <set>
#include <vector>

#include <QAbstractButton>
#include <QAbstractItemView>
#include <QComboBox>
#include <QLabel>
#include <QLineEdit>
#include <QTimerEvent>
#include <QVariant>
#include <QWidget>

#include "WidgetBlinker.h"

using namespace Gui;

namespace
{
/// The blinkers alive, for escapeArmed()
std::set<WidgetBlinker*>& blinkers()
{
    static std::set<WidgetBlinker*> all;
    return all;
}
}  // namespace

WidgetBlinker::WidgetBlinker(QObject* parent)
    : QObject(parent)
{
    blinkers().insert(this);
}

WidgetBlinker::~WidgetBlinker()
{
    blinkers().erase(this);
}

void WidgetBlinker::add(QWidget* widget, const QString& altText,
                        std::function<void()> onEscape)
{
    QString text;
    int index = -1;
    if (auto w = qobject_cast<QComboBox*>(widget)) {
        index = w->currentIndex();
        text = w->itemText(index);
    }
    else if (auto w = qobject_cast<QLineEdit*>(widget)) {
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
    if (!added && info.index >= 0 && info.index != index) {
        info.setText(info.text);  // the item it blinked before, back
    }
    info.text = text;
    info.altText = altText;
    info.index = index;
    info.onEscape = std::move(onEscape);
    if (timerId == 0) {
        timerId = startTimer(500);
    }
}

void WidgetBlinker::Info::setText(const QString& text)
{
    if (auto w = qobject_cast<QComboBox*>(widget)) {
        // the item, unless a refill made it another one: then its text is
        // its own already
        if (index < 0 || index >= w->count()
            || (w->itemText(index) != this->text && w->itemText(index) != altText)) {
            return;
        }
        int width = w->width();
        w->setItemText(index, text);
        w->setMinimumWidth(std::max(width, w->sizeHint().width()));
    }
    else if (auto w = qobject_cast<QLineEdit*>(widget)) {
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

bool WidgetBlinker::anyArmed()
{
    for (WidgetBlinker* blinker : blinkers()) {
        for (auto& v : blinker->widgets) {
            QWidget* w = v.second.widget.data();
            if (w && w->isVisible() && v.second.onEscape) {
                return true;
            }
        }
    }
    return false;
}

bool WidgetBlinker::escapeArmed()
{
    // the callbacks first, then the calls: each ends a waiting, and with it
    // takes its widget out of its blinker
    std::vector<std::function<void()>> calls;
    for (WidgetBlinker* blinker : blinkers()) {
        for (auto& v : blinker->widgets) {
            QWidget* w = v.second.widget.data();
            if (w && w->isVisible() && v.second.onEscape) {
                calls.push_back(v.second.onEscape);
            }
        }
    }
    for (auto& call : calls) {
        call();
    }
    return !calls.empty();
}

void WidgetBlinker::timerEvent(QTimerEvent* ev)
{
    if (ev->timerId() == timerId) {
        for (auto& v : widgets) {
            Info& info = v.second;
            if (auto w = qobject_cast<QComboBox*>(info.widget.data())) {
                if (w->view() && w->view()->isVisible()) {
                    info.setText(info.text);  // the list open: still
                    continue;
                }
                const QString shown = w->itemText(w->currentIndex());
                if (w->currentIndex() != info.index
                    || (shown != info.text && shown != info.altText)) {
                    // another item shown, or the list refilled: the one it
                    // blinked back, this one blinks
                    info.setText(info.text);
                    info.index = w->currentIndex();
                    info.text = w->itemText(info.index);
                }
            }
            info.setText(blink ? info.altText : info.text);
        }
        blink = !blink;
    }
}

#include "moc_WidgetBlinker.cpp"  // NOLINT
