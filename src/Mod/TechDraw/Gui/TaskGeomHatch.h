/***************************************************************************
 *   Copyright (c) 2017 WandererFan <wandererfan@gmail.com>                *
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

#ifndef GUI_TASKVIEW_TASKGEOMHATCH_H
#define GUI_TASKVIEW_TASKGEOMHATCH_H

#include <App/HeldObject.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/TechDraw/TechDrawGlobal.h>


namespace App
{
class DocumentObject;
}

namespace TechDraw
{
class DrawGeomHatch;
}

namespace Gui
{
class EditSteps;
}


namespace TechDrawGui
{
class Ui_TaskGeomHatch;
class ViewProviderGeomHatch;
class TaskReferenceList;

class TaskGeomHatch : public QWidget
{
    Q_OBJECT

public:
    TaskGeomHatch(TechDraw::DrawGeomHatch* inHatch, TechDrawGui::ViewProviderGeomHatch* inVp, bool mode);
    ~TaskGeomHatch() override = default;

    virtual bool accept();
    virtual bool reject();
    /// The view hatched and the hatch, by name
    std::vector<App::DocumentObjectT> standsOn() const;
    void setCreateMode(bool mode) { m_createMode = mode;}
    bool getCreateMode() const { return m_createMode; }

protected:
    void changeEvent(QEvent *event) override;
    void initUi();
    void updateValues();
    void getParameters();
    QStringList listToQ(std::vector<std::string> inList);

protected Q_SLOTS:
    void onFileChanged();

private:
    std::unique_ptr<Ui_TaskGeomHatch> ui;
    App::HeldObject<TechDraw::DrawGeomHatch> m_hatch;
    App::HeldObject<TechDraw::DrawView> m_source;
    /// The hatch's; throws with the hatch gone
    TechDrawGui::ViewProviderGeomHatch* hatchView() const;
    std::string m_file;
    std::string m_name;
    double m_scale;
    double m_weight;
    App::Color m_color;
    std::string m_origFile;
    std::string m_origName;
    double m_origScale;
    double m_origWeight;
    App::Color m_origColor;
    double m_rotation;
    double m_origRotation;
    Base::Vector3d m_offset;
    Base::Vector3d m_origOffset;

    bool m_createMode;

    /// The faces listed, with Reattach; what was found by name alone taken
    /// once the panel is up, in its transaction (the reporter, 2026-11-26)
    void addReferences();
    void takeByName();
    /// The guesses left handed to the hatch for the page to draw
    void showGuesses();
    /// OK's: the guesses left written into Source
    void acceptGuesses();
    /// The hatch drawn on its Source again
    void dropGuesses();
    TaskReferenceList* m_refs = nullptr;
    /// An edit's changes: each a step of its own, or the edit one held to OK,
    /// as the other TechDraw edits (register 396); null for a creation, which
    /// is the command's transaction held to OK whatever the setting
    Gui::EditSteps* m_steps = nullptr;

private Q_SLOTS:
        void onNameChanged();
        void onScaleChanged();
        void onLineWeightChanged();
        void onColorChanged();
        void onRotationChanged();
        void onOffsetChanged();

};

class TaskDlgGeomHatch : public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgGeomHatch(TechDraw::DrawGeomHatch* inHatch, TechDrawGui::ViewProviderGeomHatch* inVp, bool mode);
    ~TaskDlgGeomHatch() override;

    /// is called the TaskView when the dialog is opened
    void open() override;
    /// is called by the framework if an button is clicked which has no accept or reject role
    void clicked(int) override;
    /// is called by the framework if the dialog is accepted (Ok)
    bool accept() override;
    /// is called by the framework if the dialog is rejected (Cancel)
    bool reject() override;
    bool isAllowedAlterDocument() const override
    { return false; }
    void setCreateMode(bool mode);

    void update();

private:
    TaskGeomHatch * widget;
    Gui::TaskView::TaskBox* taskbox;
};

} //namespace TechDrawGui

#endif // #ifndef GUI_TASKVIEW_TASKGEOMHATCH_H
