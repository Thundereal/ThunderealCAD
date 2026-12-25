// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_WIDGETBLINKER_H
#define GUI_WIDGETBLINKER_H

#include <functional>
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
 * A button, a label or a line edit's placeholder, or the item a combo box
 * shows (a pattern's "Select reference..."). A button keeps the width of the
 * wider text while it blinks, a combo box the width it grew to, so the panel
 * does not jump with the texts, and is given back its own (or the one PartDesign's fitTaskWidgets()
 * set meanwhile, property "fitMinWidth") once it stops. A combo box follows
 * the item it shows -- a Path pattern's, refilled after each pick, shows the
 * path taken so far -- and does not blink while its list is open.
 *
 * A widget added with an `onEscape` is armed: escapeArmed() -- what an
 * Escape in an edit asks before anything else does with it -- calls it, so
 * Esc ends the waiting (register 369, the user: "in PartDesign selection
 * mode, does ESC cancel's the mode. Add that if not"). The panel stays, and
 * a second Esc does what a plain one does.
 *
 * A right or a middle click in a view ends the waiting the same way; a
 * drag with either (a pan, a rotation) keeps it (register 468).
 *
 * Moved from PartDesign's TaskFeatureParameters, which forwards to it, so
 * that the panels of other workbenches (TechDraw's Reattach) blink the same.
 */
class GuiExport WidgetBlinker: public QObject
{
    Q_OBJECT

public:
    /// The property a widget has while it blinks: its text is one of two that
    /// come and go
    static constexpr const char* BlinksKey = "widgetBlinks";
    /// And the property that says which two, a QStringList: whoever measures
    /// it can reckon with the longer one before it has shown
    static constexpr const char* TextsKey = "widgetBlinkTexts";

    explicit WidgetBlinker(QObject* parent = nullptr);
    ~WidgetBlinker() override;

    /// Start `widget` blinking between its present text and `altText`;
    /// again for a widget already blinking takes its present text anew.
    /// With `onEscape`, it is armed: escapeArmed() calls it, and it is to
    /// end the waiting -- remove() included.
    void add(QWidget* widget, const QString& altText = QString(),
             std::function<void()> onEscape = {});
    /// Stop it, its own text and width back
    void remove(QWidget* widget);
    /// Whether `widget` is blinking
    bool contains(QWidget* widget) const;

    /** An Escape that nothing more particular took -- no drag, no tool, no
     * box selection -- ends the waiting of every armed widget shown, of
     * every blinker; true if there was one, and the key is then taken.
     */
    static bool escapeArmed();
    /// Whether a widget shown is armed: what escapeArmed() would end
    static bool anyArmed();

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
        /// a combo box's item blinking, -1 for another widget
        int index = -1;
        std::function<void()> onEscape;
        void setText(const QString& text);
    };
    std::unordered_map<void*, Info> widgets;
    int timerId = 0;
    bool blink = false;
};

}  // namespace Gui

#endif  // GUI_WIDGETBLINKER_H
