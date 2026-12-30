/***************************************************************************
 *   Copyright (c) 2019 WandererFan <wandererfan@gmail.com>                *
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

#ifndef TECHDRAWGUI_TASKTEXTLEADER_H
#define TECHDRAWGUI_TASKTEXTLEADER_H

#include <QPointer>

#include "QGILeaderLine.h"
#include "QGTracker.h"

#include <App/DocumentObserver.h>
#include <Base/Vector3D.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

namespace Gui
{
class EditSteps;
}

namespace TechDraw
{
class DrawPage;
class DrawView;
class DrawLeaderLine;
}

namespace TechDrawGui
{
class QGIView;
class QGIPrimPath;
class QGTracker;
class QGEPath;
class QGMText;
class QGSPage;
class MDIViewPage;
class ViewProviderPage;
class ViewProviderLeader;
class Ui_TaskLeaderLine;

class TaskLeaderLine : public QWidget
{
    Q_OBJECT

public:
    TaskLeaderLine(TechDraw::DrawView* baseFeat,
                   TechDraw::DrawPage* page);
    explicit TaskLeaderLine(TechDrawGui::ViewProviderLeader* leadVP);
    ~TaskLeaderLine() override = default;

    virtual bool accept();
    virtual bool reject();
    /// The page, the view it points at, and the line once it is made
    std::vector<App::DocumentObjectT> standsOn() const;
    virtual void setCreateMode(bool mode) { m_createMode = mode; }
    virtual bool getCreateMode() { return m_createMode; }
    /// Whether its changes go in a transaction held to OK or Cancel; not
    /// in an edit where each is a step of its own (Gui::EditSteps,
    /// PerViewEdit)
    bool holdsTransaction() const;
    void updateTask();
    void saveButtons(QPushButton* btnOK,
                     QPushButton* btnCancel);
    void enableTaskButtons(bool enable);
    void recomputeFeature();

public Q_SLOTS:
    void onTrackerClicked(bool clicked);
    void onCancelEditClicked(bool clicked);
    void onTrackerFinished(std::vector<QPointF> pts, TechDrawGui::QGIView* qgParent);

protected:
    void trackerPointsFromQPoints(std::vector<QPointF> pts);
    void changeEvent(QEvent *event) override;
    void startTracker();
    void removeTracker();
    void abandonEditSession();

    void createLeaderFeature(std::vector<Base::Vector3d> converted);
    void updateLeaderFeature();
    void commonFeatureUpdate();
    void removeFeature();

    void setUiPrimary();
    void setUiEdit();
    void enableVPUi(bool enable);
    void setEditCursor(QCursor cursor);

    QGIView* findParentQGIV();
    int getPrefArrowStyle();
    double prefWeight() const;
    App::Color prefLineColor();

   void saveState();
   void restoreState();

protected Q_SLOTS:
    void onPointEditComplete();

private:
    std::unique_ptr<Ui_TaskLeaderLine> ui;

    QPointer<QGTracker> m_tracker;

    /// The line, the view it is on and their page, by name: each null once it
    /// is deleted, and what is drawn of it asked of its page each time, never
    /// kept (register 1465)
    App::DocumentObjectT m_line;
    App::DocumentObjectT m_base;
    App::DocumentObjectT m_page;
    TechDraw::DrawLeaderLine* getLine() const;
    ViewProviderLeader* getLineView() const;
    TechDraw::DrawView* getBase() const;
    TechDraw::DrawPage* getPage() const;
    ViewProviderPage* getPageView() const;
    QGSPage* getScene() const;
    MDIViewPage* getWindow() const;
    void restoreContextMenu();

    std::string m_leaderName;
    std::string m_leaderType;

    std::vector<Base::Vector3d> m_trackerPoints;
    Base::Vector3d m_attachPoint;

    bool m_createMode;

    QGTracker::TrackerMode m_trackerMode;
    Qt::ContextMenuPolicy  m_saveContextPolicy;
    bool m_inProgressLock;

    /// The item whose points are being dragged
    QPointer<QGILeaderLine> m_qgLine;
    QPushButton* m_btnOK;
    QPushButton* m_btnCancel;

    int m_pbTrackerState;

    std::vector<Base::Vector3d> m_savePoints;
    double m_saveX;
    double m_saveY;

    /// An edit's steps; none when creating
    Gui::EditSteps* m_steps = nullptr;

private Q_SLOTS:
    void onStartSymbolChanged();
    void onEndSymbolChanged();
    void onColorChanged();
    void onLineWidthChanged();
    void onLineStyleChanged();
};

class TaskDlgLeaderLine : public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgLeaderLine(TechDraw::DrawView* baseFeat,
                      TechDraw::DrawPage* page);
    explicit TaskDlgLeaderLine(TechDrawGui::ViewProviderLeader* leadVP);
    ~TaskDlgLeaderLine() override;

    /// is called the TaskView when the dialog is opened
    void open() override;
    /// is called by the framework if an button is clicked which has no accept or reject role
    void clicked(int) override;
    /// is called by the framework if the dialog is accepted (Ok)
    bool accept() override;
    /// is called by the framework if the dialog is rejected (Cancel)
    bool reject() override;
    /// is called by the framework if the user presses the help button
    bool isAllowedAlterDocument() const override
                        { return false; }
    bool holdsTransaction() const override;
    void update();

    void modifyStandardButtons(QDialogButtonBox* box) override;

private:
    TaskLeaderLine * widget;
    Gui::TaskView::TaskBox* taskbox;
};

} //namespace TechDrawGui

#endif // #ifndef TECHDRAWGUI_TASKTEXTLEADER_H
