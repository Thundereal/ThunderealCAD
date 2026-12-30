// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>
#include <set>
#include <vector>

#include <QAbstractButton>
#include <QAbstractItemView>
#include <QApplication>
#include <QComboBox>
#include <QLabel>
#include <QLineEdit>
#include <QMouseEvent>
#include <QPointer>
#include <QTimer>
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

/// Whether `w` is in a view -- a 3D view, a TechDraw page -- and not in a
/// task panel, a dock or a menu
bool inView(QObject* o)
{
    for (auto w = qobject_cast<QWidget*>(o); w; w = w->parentWidget()) {
        if (w->inherits("Gui::MDIView")) {
            return true;
        }
    }
    return false;
}

/** A right or a middle click in a view ends the waiting of the armed
 * widgets, as Esc does; a drag with either -- a pan, a rotation -- keeps
 * it (register 468, the user: "support exit re-attach mode with non-left
 * mouse button click too, but only if not dragging. Do the same for
 * PartDesign selection mode"). The press is a click while the pointer stays
 * within Qt's drag distance of it until the release. The events go on to
 * the view untouched; only the context menu of that right press, started
 * in a view while a widget was armed, is not opened -- a right click in the
 * tree or a panel is as ever. The filter exists, on the application, only
 * while a widget is armed: follow() makes it and takes it away as the
 * blinkers change, and it takes itself away when a widget is hidden -- a
 * panel closing, a document going -- and none is armed any more.
 */
class ClickEndsArmed: public QObject
{
public:
    /// On while a widget of a blinker is armed, off otherwise
    static void follow()
    {
        if (!qApp) {
            return;
        }
        QPointer<ClickEndsArmed>& f = instance();
        const bool armed = WidgetBlinker::anyArmed();
        if (armed && !f) {
            f = new ClickEndsArmed(qApp);
            f->setObjectName(QStringLiteral("ClickEndsArmed"));
            qApp->installEventFilter(f);
        }
        else if (!armed && f && f->button == Qt::NoButton && !f->noMenu) {
            f->off();
        }
    }

private:
    /// The filter, there only while it is on the application
    static QPointer<ClickEndsArmed>& instance()
    {
        static QPointer<ClickEndsArmed> filter;
        return filter;
    }

    void off()
    {
        qApp->removeEventFilter(this);
        instance() = nullptr;
        setObjectName(QString());  // gone by name now, by memory at the next turn
        deleteLater();
    }

protected:
    explicit ClickEndsArmed(QObject* parent)
        : QObject(parent)
    {}

    bool eventFilter(QObject* o, QEvent* e) override
    {
        // nothing armed any more -- the panel closed or the document went,
        // hiding the armed widget -- and no click of ours under way: off
        if (button == Qt::NoButton && !noMenu
            && (e->type() == QEvent::Hide || e->type() == QEvent::MouseButtonPress
                || e->type() == QEvent::MouseMove)
            && !WidgetBlinker::anyArmed()) {
            off();
            return false;
        }
        switch (e->type()) {
            case QEvent::MouseButtonPress: {
                auto me = static_cast<QMouseEvent*>(e);
                if (button == Qt::NoButton) {
                    noMenu = false;
                }
                if ((me->button() == Qt::RightButton || me->button() == Qt::MiddleButton)
                    && button == Qt::NoButton && inView(o) && WidgetBlinker::anyArmed()) {
                    button = me->button();
                    pressAt = me->globalPosition().toPoint();
                    dragged = false;
                    menuEaten = false;
                }
                break;
            }
            case QEvent::MouseMove: {
                auto me = static_cast<QMouseEvent*>(e);
                if (button != Qt::NoButton
                    && (me->globalPosition().toPoint() - pressAt).manhattanLength()
                        >= QApplication::startDragDistance()) {
                    dragged = true;
                }
                break;
            }
            case QEvent::MouseButtonRelease: {
                auto me = static_cast<QMouseEvent*>(e);
                if (button != Qt::NoButton && me->button() == button) {
                    const bool click = !dragged
                        && (me->globalPosition().toPoint() - pressAt).manhattanLength()
                            < QApplication::startDragDistance();
                    // where the menu comes after the release (Windows), not
                    // at the press (macOS, X11): not for this press either
                    noMenu = button == Qt::RightButton && !menuEaten;
                    button = Qt::NoButton;
                    if (click) {
                        // after the release has gone where it goes
                        QTimer::singleShot(0, [] {
                            WidgetBlinker::escapeArmed();
                            follow();
                        });
                    }
                }
                break;
            }
            case QEvent::ContextMenu:
                // only the menu of our right press, in a view
                if (inView(o) && (noMenu || button == Qt::RightButton)) {
                    noMenu = false;
                    menuEaten = button == Qt::RightButton;
                    QTimer::singleShot(0, [] { follow(); });
                    return true;
                }
                break;
            default:
                break;
        }
        return false;
    }

private:
    Qt::MouseButton button = Qt::NoButton;
    QPoint pressAt;
    bool dragged = false;
    /// the right press just released: no menu for it
    bool noMenu = false;
    /// the menu of the right press under way was not opened already
    bool menuEaten = false;
};
}  // namespace

WidgetBlinker::WidgetBlinker(QObject* parent)
    : QObject(parent)
{
    blinkers().insert(this);
}

WidgetBlinker::~WidgetBlinker()
{
    blinkers().erase(this);
    ClickEndsArmed::follow();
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
        widget->setProperty(BlinksKey, true);
    }
    info.widget = widget;
    if (!added && info.index >= 0 && info.index != index) {
        info.setText(info.text);  // the item it blinked before, back
    }
    info.text = text;
    info.altText = altText;
    widget->setProperty(TextsKey, QStringList {text, altText});
    info.index = index;
    info.onEscape = std::move(onEscape);
    ClickEndsArmed::follow();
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
        // The width it has, up to what its widest entry takes, so that it does
        // not move from one text to the other. No more than that: a box in a
        // column that had been given more held it all, its panel asked for
        // that much and was made as wide with a scroll bar's room on top, the
        // box took that too, and the panel grew by 17 px at each blink. And no
        // more than it has: a panel dragged narrow is not widened by a pick
        const int width =
            std::max(w->minimumWidth(), std::min(w->width(), w->sizeHint().width()));
        w->setItemText(index, text);
        w->setMinimumWidth(width);
    }
    else if (auto w = qobject_cast<QLineEdit*>(widget)) {
        w->setPlaceholderText(text);
    }
    else if (auto w = qobject_cast<QLabel*>(widget)) {
        w->setText(text);
    }
    else if (auto w = qobject_cast<QAbstractButton*>(widget)) {
        // the wider of its two texts, not the width it happens to have: a
        // button in a column that had been given more held it all, and its
        // panel asked for that much from then on
        const int width = std::max(w->minimumWidth(), w->sizeHint().width());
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
        // TaskTextFit::fit() gave it meanwhile
        if (auto w = it->second.widget.data()) {
            w->setProperty(BlinksKey, QVariant());
            w->setProperty(TextsKey, QVariant());
            QVariant fitted = w->property("fitMinWidth");
            w->setMinimumWidth(fitted.isValid() ? fitted.toInt() : it->second.minWidth);
        }
        widgets.erase(it);
    }
    ClickEndsArmed::follow();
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
    ClickEndsArmed::follow();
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
                    w->setProperty(TextsKey, QStringList {info.text, info.altText});
                }
            }
            info.setText(blink ? info.altText : info.text);
        }
        blink = !blink;
    }
}

#include "moc_WidgetBlinker.cpp"  // NOLINT
