// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_STRAYFOCUS_H
#define GUI_STRAYFOCUS_H

#include <QObject>
#include <QPointer>

class QMdiArea;
class QWidget;

namespace Gui
{

class MDIView;

/** Keeps the keyboard out of the views nobody chose (register 1543).
 *
 * A widget that has the keyboard and is hidden, disabled or moved away gives it
 * to the next one of the whole window that Tab would come to. A panel whose tab
 * changes, a dock that is closed: the next one may be the view of another
 * document, and the MDI area takes the sub window the keyboard is in for the
 * active one, so that document came to the front. On macOS Tab passes over
 * buttons, check boxes and tabs unless the system's keyboard navigation is on,
 * and the next one is a view far more often than elsewhere.
 *
 * The active view gets such a focus instead, whichever widget Qt had found, or
 * the main window where that view has a window of its own. It
 * is told by its reason and by the widget it leaves, one outside the MDI area
 * that is hidden or disabled by then, before the area hears of it. What moves
 * from view to view goes its way: Tab pressed by the user, and what the area
 * does as another tab is chosen, when it makes the one before small for a moment
 * and a panel in it goes out of sight.
 */
class StrayFocus: public QObject
{
public:
    explicit StrayFocus(QMdiArea* area);

    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    bool isStray(QWidget* widget, const MDIView* active) const;

    QPointer<QMdiArea> area;
    /// The widget the focus leaves cannot have it any more
    bool lost {false};
};

}  // namespace Gui

#endif  // GUI_STRAYFOCUS_H
