// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_WIDGETBLINKER_H
#define GUI_WIDGETBLINKER_H

#include <unordered_map>

#include <QObject>
#include <QPointer>
#include <QString>

#include <FCGlobal.h>

class QTimerEvent;
class QWidget;

namespace Gui
{

/** Widgets whose text blinks: a pick button that waits for a selection says
 * so by switching, every 500 ms, between its own text and another one
 * ("Selecting").
 *
 * A button, a label or a line edit's placeholder. A button keeps the width
 * it grew to while it blinks, so the panel does not jump with the texts, and
 * is given back its own (or the one PartDesign's fitTaskWidgets() set
 * meanwhile, property "fitMinWidth") once it stops.
 *
 * Moved from PartDesign's TaskFeatureParameters, which forwards to it, so
 * that the panels of other workbenches (TechDraw's Reattach) blink the same.
 */
class GuiExport WidgetBlinker: public QObject
{
    Q_OBJECT

public:
    explicit WidgetBlinker(QObject* parent = nullptr);

    /// Start `widget` blinking between its present text and `altText`;
    /// again for a widget already blinking takes its present text anew
    void add(QWidget* widget, const QString& altText = QString());
    /// Stop it, its own text and width back
    void remove(QWidget* widget);
    /// Whether `widget` is blinking
    bool contains(QWidget* widget) const;

protected:
    void timerEvent(QTimerEvent* ev) override;

private:
    struct Info
    {
        QPointer<QWidget> widget;
        QString text;
        QString altText;
        /// the widget's own minimum width, back once it stops blinking
        int minWidth = 0;
        void setText(const QString& text);
    };
    std::unordered_map<void*, Info> widgets;
    int timerId = 0;
    bool blink = false;
};

}  // namespace Gui

#endif  // GUI_WIDGETBLINKER_H
