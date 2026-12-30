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

#ifndef GUI_TASKVIEW_TASKTEXTFIT_H
#define GUI_TASKVIEW_TASKTEXTFIT_H

#include <vector>
#include <QObject>
#include <QPointer>

#include <FCGlobal.h>

class QAbstractSpinBox;
class QDialogButtonBox;
class QEvent;
class QHelpEvent;
class QLineEdit;
class QScrollArea;
class QTimer;
class QWidget;

namespace Gui
{
namespace TaskView
{

/** The texts of a dialog's page: each whole while there is room, else "...".
 *
 * fit() gives the widgets of a dialog's panels a least width of about six
 * letters, so that a panel can be made narrow (the property "fitMinWidth").
 * With those alone the panel asked for no more, and its
 * columns shared what room there was without regard to the texts: "Reversed"
 * cut in a 320 px overlay, "Include in depth" in one as wide as every text
 * needs.
 *
 * Such a widget has two least widths here: its whole text, and its few letters.
 * In a page too narrow for all of them whole, as many are whole as fit, those
 * first that take the least of it: one in a row by itself is whole at any
 * width, and the shortest of a column gives way last. (All of them were cut
 * at once until stage 34: "Reversed" with the rest of its row empty.)
 * What the page takes with all or with none is wholeWidth() and leastWidth(): the first
 * is what a panel asks for whose width nobody chose, the second what it never
 * goes below. A page with no such widget is left alone, and both are 0.
 *
 * A text that is cut all the same ends in "...", and its tool tip starts with
 * the whole of it.
 *
 * A number field among them has one least width, that of its whole value with
 * the unit: half a number reads as another one (register 953). The names give
 * way before it, and one that has less room all the same shows its first
 * figures. A combo box is as a name: the text it shows whole, or few letters.
 */
class TaskTextFit: public QObject
{
    Q_OBJECT

public:
    TaskTextFit(QWidget* panel, QScrollArea* area);

    /** Gives the buttons, check boxes, spin boxes, combo boxes and labels under
     * \a root a minimum width of a few letters, where Qt's would be their whole
     * text (a check box), the style's (75 px a push button on Windows) or the
     * widest value (144 px a quantity spin box), so that a task panel narrows
     * with its dock. A wider one never; a label's own minimum stays (one set to
     * line up a column of them), and so does the width of a widget held below
     * its text by a maximum, or placed by its parent's own code. A container
     * whose policy keeps it at its preferred width or more is made able to
     * shrink. A widget with the property "keepOwnWidth" set keeps its width (a
     * reference row's buttons).
     *
     * A text with tags or of several lines cannot end in "...": it is wrapped
     * where it is long. A form's field goes below its name where a row has no
     * room for both. Of a stack of pages, a tab widget's too, only the one
     * shown counts: the widest of the others held the panel (register 1116). The
     * title of a box of other widgets ends in "..." too.
     */
    static void fit(QWidget* root);

    /** The buttons of a panel, OK and Cancel, no narrower than their texts, but
     * not each 75 or 80 px as the style would have them: four with short texts
     * held a panel (register 1116)
     */
    static void fitButtons(QDialogButtonBox* box);

    /// The panel's least width with the few letters, 0 with no such widget
    int leastWidth() const
    {
        return least;
    }
    /** The panel's least width with every text whole, 0 with no such widget.
     * The most it has been since the page was made: a panel whose texts
     * change with its mode (the Pad's Type, the Hole's thread) stays as wide
     * as the widest of them takes, and does not move back and forth.
     */
    int wholeWidth() const
    {
        return wholeMost;
    }

    /** A form's own minimum width raised to what its layout needs, and let
     * down again with it (register 854, see the definition). Returns whether
     * one moved.
     */
    static bool raiseFormFloors(QWidget* panel);

    /// Whether the widget is a text of such a panel and is cut now: its tool
    /// tip is this class's to show, the whole text first
    static bool showsCut(const QWidget* widget);

Q_SIGNALS:
    /// leastWidth() or wholeWidth() changed
    void changed();

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    struct Text
    {
        QPointer<QWidget> widget;
        int few = 0;
        int whole = 0;
        /// The page's width from which on it is whole
        int from = 0;
        /// A form's field: `few` and `whole` are the width all of the form's
        /// fields have, and this is what its own text takes; else 0
        int wish = 0;
    };
    /// Looks the page over again, and measures it if something moved
    void check();
    void watch(QWidget* widget);
    /// Fits what a panel made after it was: another kind of pattern has other
    /// fields, and with their whole widths the dock could not be made narrow
    void fitAdded();
    /// The height for a form that wraps, where nothing above it asks for it
    void heighten(QWidget* holder);
    /// Looks again when the field's value is another one
    void watchNumber(QAbstractSpinBox* box);
    /// The first figures in sight where not all of them are, while nobody types
    static void showHead(const QWidget* field);
    void watchEdit(QLineEdit* edit);
    /// The page's texts at their whole width where \a room is enough for it
    /// (Text::from), the others at their few letters
    void give(int room);
    /// As the room is now
    void giveForRoom();
    /// The page's room across, the same whichever texts are whole
    int room() const;
    /// Finds `high`, and gives the texts anew
    void reckonHeight();
    /// Finds each one's Text::from, and with them least and wholeNow
    void measure();
    /// wholeNow with every form's names beside their fields
    void measureForms();
    void evenFields(std::vector<Text>& found);
    /// No two names side by side are cut to the same letters
    static void tellApart(std::vector<Text>& found);
    /// The widest Text::from within \a room: two rooms with the same one have
    /// the same texts whole
    int stepOf(int room) const;
    /// The panel's least width as it is now, every layout asked anew
    int need() const;
    void refresh() const;
    /// What a measure depends on: the same, and nothing is measured again
    std::vector<int> state() const;
    static bool paintCut(QWidget* widget);
    static bool showWholeTip(QWidget* widget, QHelpEvent* event);

    QWidget* panel;
    QPointer<QScrollArea> area;
    QTimer* timer;
    std::vector<Text> texts;
    std::vector<int> measured;
    int least = 0;
    int wholeNow = 0;
    int wholeMost = 0;
    /// The page's least height, the greater of all texts whole and none
    int high = 0;
    /// The step (stepOf()) the texts are given for
    int given = -1;
    bool busy = false;
};

}  // namespace TaskView
}  // namespace Gui

#endif  // GUI_TASKVIEW_TASKTEXTFIT_H
