// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#ifndef PMIGUI_TASKCALLOUT_H
#define PMIGUI_TASKCALLOUT_H

#include <map>
#include <memory>
#include <optional>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include <fastsignals/signal.h>

#include <App/DocumentObserver.h>
#include <Base/Placement.h>
#include <Gui/Selection/Selection.h>
#include <Mod/PMI/App/Annotation.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>

#include "PanelWidth.h"

class QCheckBox;
class QComboBox;
class QDoubleSpinBox;
class QFormLayout;
class QLabel;
class QLineEdit;
class QListWidget;
class QPlainTextEdit;
class QPushButton;
class QSpinBox;
class QToolButton;

namespace Gui
{
class ViewerContext;
class WidgetBlinker;
}

namespace PMI
{
class Callout;
}

namespace PMIGui
{

/** What a double click on an annotation edits (register 974): a dimension's
 * deviations and decimals, a note's text, and for every kind the text height
 * and whether it is placed automatically. Each change is written to the
 * annotation at once, so the view follows; the dialog around it makes all of
 * it one undo step, or puts it back.
 *
 * Only the field the user changed is written, and a number is shown whole
 * (the exact field of register 724): a file's 0.00127 mm, finer than the
 * decimals a field shows by default, is not rounded because another row of
 * the panel was changed.
 *
 * A row is there only for the kinds that have its property: to add one, make
 * the field in the constructor with what writes it, and read it in fill().
 *
 * Reattach (register 975): each side the annotation is on is a row -- what
 * it is on, in red with what is missing when that is lost, and a Pick
 * button. While the button is down, the faces, edges or points selected in
 * the 3D view are what the side is on, at once, so the value and the place
 * are seen; a pick that does not suit the annotation is refused, named, and
 * changes nothing. The annotations on the same place are listed under the
 * side, ticked: a ticked one moves along.
 */
class TaskCallout: public QWidget, public Gui::SelectionObserver
{
    Q_OBJECT

public:
    explicit TaskCallout(PMI::Callout* obj, QWidget* parent = nullptr);
    ~TaskCallout() override;

    PMI::Callout* object() const;
    /// The fields from the annotation: after something else changed it
    void fill();
    /// Said under its name while the PMI view active in the 3D view in front
    /// does not show it: gone on to from the group, it would be looked for in
    /// vain (register 1241)
    void sayHidden();
    /// Said below it while a datum is active: which target the next spot is
    /// (ActiveDatum, register 1386), with a link to let go of the datum
    void sayNextTarget();
    /// A note just made: its text selected and the keys going to it
    void typeText();
    /// The text height the user gave in this panel, typed or applied to all;
    /// 0 when it was left as it was
    double givenTextHeight() const;
    /// Reattach: the Pick button of the first side that is missing, else of
    /// the first side, pressed
    void startPick();
    /// No button waits any more, and a selection is no pick: the panel is
    /// about to go -- what is still selected then is not taken once more,
    /// after the step it would belong to is over
    void endPick();
    /// Whether a Pick button waits: what is selected is for it
    bool isPicking() const
    {
        return _armed >= 0;
    }

private:
    /// After a field wrote its property: the annotation drawn again, with
    /// what is stacked on it
    void changed();

    /// Every annotation of the part at this one's text height
    void applyToAll();

    /// A datum's letter, the first row (register 1161)
    void addLetter(QFormLayout* form);
    /// A letter typed: the datum's at once, with the tolerances citing it;
    /// one it can not have is not taken, and why is said
    void typedLetter(const QString& text);

    /// The planes it can be put in, and the one it is in; no row where its
    /// kind leaves no choice
    void showPlanes();
    /// Into the plane chosen, seen at once: the automatic one, or one of the
    /// user's, from then on where it was put, as after a drag
    void putInPlane(const QString& name);

    /// An annotation on the same place as a side, when the panel opened
    struct Other
    {
        App::DocumentObjectT obj;
        std::size_t side = 0;
        /// As it was then, found or missing: put back when its tick is
        /// taken away
        PMI::Annotation::Kept was;
    };
    /// A side's row
    struct Side
    {
        QWidget* row = nullptr;
        QLabel* name = nullptr;
        QLabel* label = nullptr;
        QPushButton* pick = nullptr;
        QListWidget* others = nullptr;
        std::vector<Other> same;
    };
    void addSides(QFormLayout* form);
    void addElements(QFormLayout* form);
    void addKind(QFormLayout* form);
    /// Each side's label: what it is on now
    void showSides();
    void arm(std::size_t side, bool on);
    /** What is selected, taken as what the annotation is on (register 1143).
     * A click takes the place of what it was on: of all of it, of the line
     * selected in the list, or of the side whose button waits. With Ctrl it
     * is added, or taken out if it was there; so is, without Ctrl, what is
     * clicked while Add waits. \a removed: something left the selection
     */
    void picked(bool removed);
    /// The elements it is on, both sides of a distance, in order
    std::vector<std::string> present() const;
    /// Put on \a elements of \a part: a dimension as what it is, or what
    /// these make, or as \a type; another annotation as it is
    bool putOn(App::DocumentObject* part, const std::vector<std::string>& elements, long type,
               std::string& why);
    /// Its automatic position from now on chosen for who looks at it here
    /// (Callout::Reader)
    static void readFromHere(PMI::Callout* callout, const Base::Placement* seen = nullptr);
    bool putSide(std::size_t side, App::DocumentObject* part,
                 const std::vector<std::string>& elements, std::string& why);
    /// After it was put on something else: the ticked ones along, the
    /// stacks, the fields
    void moved(std::size_t side);
    /// Of a length its deviations go when it becomes an angle, and come back
    /// with a length again while the panel is up
    void keepDeviations(bool wasAngular);
    /// The list of the elements, where there are several, and the kinds of
    /// dimension they have, where there is a choice
    void showElements();
    void removeElement();
    /// An element of \a side lit in the 3D view, as the tree lights what the
    /// pointer is on; none with \a name empty. A name alone says nothing
    void light(std::size_t side, const std::string& name);
    void lightOff();
    /// The pointer on a line or a side's row, and Delete in the list
    bool eventFilter(QObject* watched, QEvent* event) override;
    void hideEvent(QHideEvent* event) override;
    void refuse(const QString& why);
    /// An annotation of a side's list ticked or unticked
    void moveOther(std::size_t side, int row);
    /// The stacks of this annotation and the listed ones as their places are
    /// now: one that left the place of the annotation it stood under stands
    /// under the next above that is still on its place, or by itself; one
    /// that is back stands where it stood. Drawn anew
    void restack();
    void onSelectionChanged(const Gui::SelectionChanges& msg) override;

    App::DocumentObjectT _obj;
    /// Whose panel it is, at its head
    QLabel* _name = nullptr;
    QLabel* _hidden = nullptr;
    QLabel* _nextTarget = nullptr;
    bool _filling = false;
    bool _heightGiven = false;
    std::vector<Side> _sides;
    /// This annotation and the listed ones, each with what it stood under
    /// when the panel opened
    std::vector<std::pair<App::DocumentObjectT, App::DocumentObjectT>> _stack;
    int _armed = -1;
    bool _picking = false;
    QToolButton* _add = nullptr;
    QToolButton* _remove = nullptr;
    QListWidget* _elements = nullptr;
    /// What light() has lit
    App::SubObjectT _lit;
    QComboBox* _kind = nullptr;
    /// While a button waits: what the selection is taken with, and where in
    /// it; how many were selected
    std::vector<std::string> _base;
    int _at = -1;
    std::size_t _had = 0;
    /// Where the part was seen as each side was picked: of one part in two
    /// places no distance is measured from one to the other
    std::map<int, Base::Placement> _seen;
    /// A length's deviations and fit, kept while it is an angle
    std::unique_ptr<std::tuple<double, double, std::string>> _deviations;
    QLabel* _pickNote = nullptr;
    Gui::WidgetBlinker* _blinker = nullptr;

    QLineEdit* _letter = nullptr;
    QLabel* _letterNote = nullptr;
    QDoubleSpinBox* _upper = nullptr;
    QDoubleSpinBox* _lower = nullptr;
    QSpinBox* _decimals = nullptr;
    QPlainTextEdit* _text = nullptr;
    QDoubleSpinBox* _textHeight = nullptr;
    QCheckBox* _autoPlace = nullptr;
    PanelWidth::ElideComboBox* _plane = nullptr;
    /// The plane chosen last here: of two that are one (along the face, the
    /// top) the list goes on showing what was picked
    QString _planeName;
    /// The present view's, as it was when it was chosen
    Base::Rotation _viewPlane;
};

/** The panel of one annotation at a time, of any kind: a geometric
 * tolerance's frame builder first, then what TaskCallout has. It goes on to
 * another annotation without closing (setObject(), register 1150): what was
 * given to one is an undo step, ended as the panel goes on. OK keeps all,
 * each an undo of its own; Cancel puts back everything since the panel
 * opened, on every annotation it was on. The edit ended from elsewhere (End
 * edit) keeps it, as OK does. A text height given in the panel and kept is
 * the size of the annotations made after it (PMIGuiParams::TextHeight), in
 * every document and after a restart.
 *
 * The program's edit is that of the annotation the panel was opened on,
 * host(), as long as the panel is up; that one's view provider hands what the
 * pointer does to the one shown (ViewProviderCallout::shown()).
 *
 * For an annotation its command has just made (\a made) the panel is part
 * of that command's step: OK ends the step, Cancel takes the annotation
 * away again.
 */
class TaskDlgCallout: public Gui::TaskView::TaskDialog, public Gui::SelectionObserver
{
    Q_OBJECT

public:
    explicit TaskDlgCallout(PMI::Callout* obj, bool made = false);
    ~TaskDlgCallout() override;

    /// The annotation it shows, or null once that is gone
    App::DocumentObject* object() const
    {
        return _obj.getObject();
    }
    /// The annotation it was opened on: the one in edit
    App::DocumentObject* host() const
    {
        return _host.getObject();
    }
    /// Its edit is over, and it goes as soon as the event handled now is done
    bool isOver() const
    {
        return _ended;
    }
    /// Where the one shown was pressed or made last, of the places a view
    /// shows it at through links: its space in the view's. Null before
    const Base::Placement* seenAt() const
    {
        return _seenAt ? &*_seenAt : nullptr;
    }
    void setSeenAt(const Base::Placement& space)
    {
        _seenAt = space;
    }
    /// On to another annotation of the same document: the present one's
    /// step ends, and the panel shows this one
    void setObject(PMI::Callout* next);
    /// Whether it waits for a pick: a press or a selection is for that then
    bool isPicking() const
    {
        return _widget->isPicking();
    }

    bool accept() override;
    bool reject() override;
    /// The edit ends without OK or Cancel: what was changed is kept, as one
    /// undo step. Nothing once either button has ended it
    void keep();
    /// The annotation was changed from outside the panel (dragged in the
    /// view): the fields show what it has now
    void refill();
    /// What shows of \a doc's annotations changed: another PMI view is active,
    /// or an eye was clicked
    static void eyesChanged(const App::Document* doc);
    /// Another datum of \a doc is active, or none, or it has a target more
    static void nextTargetChanged(const App::Document* doc);
    /// Reattach from the menu: the panel waits for a pick at once
    void startPick();
    /** \a going are about to be deleted (register 1241). The panel goes on
     * first where the annotation it shows is one of them: to the next one of
     * the same PMI view, in the tree's order, behind the last to the one before
     * it, then the same in the group; with none left it closes, as by OK. The
     * edit is another one's then where the one it was opened on goes: that has
     * a panel of its own, which takes over this one's steps, for its Cancel
     */
    void makeWay(const std::vector<App::DocumentObject*>& going);
    /// The undo step open now is one of those Cancel takes back: a deletion
    /// while the panel is up
    void takeStep();
    /// A command is about to close the open step. Ended here with \a whole,
    /// the document's recompute is in it, and no step of its own after it. A
    /// step is open again once the command is over
    void stepEnds(bool whole);

    /** The panel up now, where the PMI commands may make an annotation beside
     * it (register 1254): one of \a doc, that waits for no pick. Else null
     */
    static TaskDlgCallout* takingNew(const App::Document* doc);
    /// A command is about to make one, in a step of its own: what is typed and
    /// not confirmed is taken first, and the present step ends
    void aboutToMake();
    /// It made \a obj in step \a step, which is ended: Cancel's to take back,
    /// and the panel goes on to the new one
    void made(PMI::Callout* obj, int step);
    /// It made nothing: the panel goes on with the one it has
    void madeNone();
    /// The text height given in the panel, for one made while it is up; 0: none
    double givenHeight() const
    {
        return _height;
    }
    QDialogButtonBox::StandardButtons getStandardButtons() const override
    {
        return QDialogButtonBox::Ok | QDialogButtonBox::Cancel;
    }

private:
    void onSelectionChanged(const Gui::SelectionChanges& msg) override;
    /// On to the annotation that is selected, where one is and nothing else
    void follow();
    /// The boxes for \a obj: the frame builder for a tolerance alone
    void show(PMI::Callout* obj);
    void openStep();
    /// The panel's own step is the one open; one closed by a command is
    /// Cancel's to take back all the same
    void holdStep();
    void addStep(int step);
    /// Once what runs now is over, a step is open again for what is changed next
    void goOnLater();
    /// Of those not in \a going, the one the panel goes on to from \a from
    static PMI::Callout* nextOf(PMI::Callout* from, const Gui::ViewerContext* viewer,
                                const std::vector<App::DocumentObject*>& going);
    /// What was given to the annotation shown: one undo step, none where
    /// nothing was changed
    void endStep();
    /// The text height given to the one shown, the size of the next ones
    /// made once the edit is kept
    void takeHeight();

    Gui::TaskView::TaskBox* _frameBox = nullptr;
    Gui::TaskView::TaskBox* _box = nullptr;
    QWidget* _frame = nullptr;
    TaskCallout* _widget = nullptr;
    App::DocumentObjectT _obj;
    App::DocumentObjectT _host;
    /// The steps ended so far: Cancel's to take back
    std::vector<int> _steps;
    /// The one opened last, which any command may have closed since
    int _step = 0;
    bool _goingOn = false;
    double _height = 0.0;
    std::optional<Base::Placement> _seenAt;
    fastsignals::scoped_connection _deleted;
    fastsignals::scoped_connection _undone;
    fastsignals::scoped_connection _redone;
    bool _ended = false;
    bool _following = false;
};

}  // namespace PMIGui

#endif  // PMIGUI_TASKCALLOUT_H
