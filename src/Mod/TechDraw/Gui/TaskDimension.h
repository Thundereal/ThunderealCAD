/***************************************************************************
 *   Copyright (c) 2021 Uwe Stöhr <uwestoehr@lyx.org>                      *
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

#ifndef GUI_TASKVIEW_TASKDIMENSION_H
#define GUI_TASKVIEW_TASKDIMENSION_H

#include <App/DocumentObserver.h>
#include <Gui/Selection.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/TechDraw/TechDrawGlobal.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>

namespace Gui
{
class EditSteps;
}

namespace TechDrawGui
{

class QGIViewDimension;
class ReattachPicker;
class ViewProviderDimension;
class Ui_TaskDimension;
class TaskDimension : public QWidget
{
    Q_OBJECT

public:
    TaskDimension(QGIViewDimension *parent, ViewProviderDimension *dimensionVP);
    ~TaskDimension() override;

public:
    virtual bool accept();
    virtual bool reject();
    void recomputeFeature();
    /// Whether its changes go in a transaction held to OK or Cancel; not
    /// when each is a step of its own (Gui::EditSteps, PerViewEdit)
    bool holdsTransaction() const;

private Q_SLOTS:
    void onTheoreticallyExactChanged();
    void onEqualToleranceChanged();
    void onOvertoleranceChanged();
    void onUndertoleranceChanged();
    void onFormatSpecifierChanged();
    void onArbitraryChanged();
    void onFormatSpecifierOverToleranceChanged();
    void onFormatSpecifierUnderToleranceChanged();
    void onArbitraryTolerancesChanged();
    void onFlipArrowheadsChanged();
    void onColorChanged();
    void onFontsizeChanged();
    void onDrawingStyleChanged();
    void onOverrideToggled();
    void onDimAngleChanged();
    void onExtAngleChanged();
    void onDimUseDefaultClicked();
    void onDimUseSelectionClicked();
    void onExtUseDefaultClicked();
    void onExtUseSelectionClicked();

private:
    /// What a recompute does not guess, guessed here as the panel opens: for a
    /// reference that is missing, the element at its number, and for one
    /// whose saved name another element carries now, that element (the
    /// reporter, 2026-11-26: "naming match auto fix should only be done when
    /// double click editing with warning to user"; register 449: "guess/
    /// fallback only happen on edit"). Nothing is changed by it: the
    /// dimension is drawn measured from the guess, in the error colour, and
    /// said, until OK accepts it -- so Cancel leaves it exactly as it was.
    void takeGuesses();
    /// The guesses left handed to the dimension, and the page and the panel
    /// showing them
    void showGuesses();
    /// OK's: the guesses written into the references -- their geometry saved,
    /// the mark of what is missing gone -- in one step
    void acceptGuesses();
    /// The guesses dropped, the dimension drawn as it is
    void dropGuesses();
    /// The references listed, the guessed ones as guessed
    void fillReferences();
    /// The recompute's error, and what is guessed
    void showMessage();
    /// The 2D reference `index` put on `sub`, a step of its own
    bool reattach(int index, const std::string& sub);
    /// The 2D references put on `subs`, a set gathered by Reattach; one
    /// step for the press, `first` its first
    bool reattachSet(const std::vector<std::string>& subs, bool first);
    TechDraw::DrawViewDimension* getDim() const;
    ViewProviderDimension* getDimView() const;
    /// What the page shows of it drawn anew, if the page shows it
    void redraw();

    std::map<int, TechDraw::DrawViewDimension::EditGuess> m_guesses;
    std::unique_ptr<Ui_TaskDimension> ui;
    /// The dimension, by its name: null once it is deleted, and what is
    /// drawn of it asked of its page each time, never kept (register 1465)
    App::DocumentObjectT m_dimension;
    Gui::EditSteps *m_steps;
    /// Reattach: the references walked, each put on the element picked
    ReattachPicker *m_picker = nullptr;
    /// The step the last Reattach press made, 0 for none
    int m_pressTid = 0;
    std::pair<double, bool> getAngleFromSelection();
};

class TaskDlgDimension : public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgDimension(QGIViewDimension *parent, ViewProviderDimension *dimensionVP);
    ~TaskDlgDimension() override;

public:
    /// is called the TaskView when the dialog is opened
    void open() override;
    /// is called by the framework if an button is clicked which has no accept or reject role
    void clicked(int) override;
    /// is called by the framework if the dialog is accepted (Ok)
    bool accept() override;
    /// is called by the framework if the dialog is rejected (Cancel)
    bool reject() override;
    /// is called by the framework if the user presses the help button
    void helpRequested() override { return;}
    bool isAllowedAlterDocument() const override
    { return false; }
    bool holdsTransaction() const override;

    void update();

protected:

private:
    TaskDimension* widget;
    Gui::TaskView::TaskBox* taskbox;
};

} //namespace TechDrawGui

#endif // #ifndef GUI_TASKVIEW_TASKDIMENSION_H
