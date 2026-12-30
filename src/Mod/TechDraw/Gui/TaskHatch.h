/***************************************************************************
 *   Copyright (c) 2020 FreeCAD Developers                                 *
 *   Author: Uwe Stöhr <uwestoehr@lyx.org>                                 *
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

#ifndef GUI_TASKVIEW_TASKHATCH_H
#define GUI_TASKVIEW_TASKHATCH_H

#include <App/HeldObject.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/TechDraw/TechDrawGlobal.h>
#include <Mod/TechDraw/App/DrawHatch.h>

#include "ui_TaskHatch.h"


class Ui_TaskHatch;

namespace App
{
class DocumentObject;
}

namespace Gui
{
class EditSteps;
}

namespace TechDrawGui
{
class ViewProviderHatch;
class TaskReferenceList;

class TaskHatch : public QWidget
{
    Q_OBJECT

public:
    TaskHatch(TechDraw::DrawViewPart* inDvp, std::vector<std::string> subs);
    explicit TaskHatch(TechDrawGui::ViewProviderHatch* inVp);
    ~TaskHatch() override;

    virtual bool accept();
    virtual bool reject();
    /// The view hatched, and the hatch once there is one, by name
    std::vector<App::DocumentObjectT> standsOn() const;

protected Q_SLOTS:
    void onFileChanged();
    void onScaleChanged();
    void onColorChanged();
    void onRotationChanged();
    void onOffsetChanged();

protected:
    void changeEvent(QEvent *e) override;
    void apply(bool forceUpdate = false);

    void createHatch();
    void updateHatch();

    void setUiPrimary();
    void setUiEdit();
    /// The boxes' changes listened to, once they are filled
    void connectChanges();

    void saveHatchState();
    void getParameters();

private:
    std::unique_ptr<Ui_TaskHatch> ui;
    App::HeldObject<TechDraw::DrawHatch> m_hatch;
    App::HeldObject<TechDraw::DrawViewPart> m_dvp;
    /// The hatch's; throws with the hatch gone
    TechDrawGui::ViewProviderHatch* hatchView() const;
    std::vector<std::string> m_subs;
    std::string m_file;
    double m_scale;
    App::Color m_color;
    double m_rotation;
    Base::Vector3d m_offset;

    std::string m_saveFile;
    double m_saveScale;
    App::Color m_saveColor;
    double m_saveRotation;
    Base::Vector3d m_saveOffset;

    /// An edit's changes: each a step of its own, or the edit one held to OK,
    /// as the other TechDraw edits (register 396); null for a creation, which
    /// is one transaction held to OK ("Create Hatch") whatever the setting
    Gui::EditSteps* m_steps = nullptr;

    /// The faces listed, with Reattach; what was found by name alone taken
    /// once the panel is up (the reporter, 2026-11-26)
    void addReferences();
    void takeByName();
    /// The guesses left handed to the hatch for the page to draw
    void showGuesses();
    /// OK's: the guesses left written into Source
    void acceptGuesses();
    /// The hatch drawn on its Source again
    void dropGuesses();
    TaskReferenceList* m_refs = nullptr;
};

class TaskDlgHatch : public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgHatch(TechDraw::DrawViewPart* inDvp, std::vector<std::string> subs);
    explicit TaskDlgHatch(TechDrawGui::ViewProviderHatch* inVp);
    ~TaskDlgHatch() override;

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

    void update();

private:
    TaskHatch * widget;
    Gui::TaskView::TaskBox* taskbox;
};

} //namespace TechDrawGui

#endif // #ifndef GUI_TASKVIEW_TASKHATCH_H
