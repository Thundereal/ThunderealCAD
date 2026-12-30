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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <cmath>
# include <QStatusBar>
#endif

#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/CommandT.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/MainWindow.h>
#include <Gui/ViewProvider.h>
#include <Mod/TechDraw/App/ArrowPropEnum.h>
#include <Mod/TechDraw/App/DrawLeaderLine.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawView.h>
#include <Mod/TechDraw/App/LineGroup.h>

#include "TaskLeaderLine.h"
#include "ui_TaskLeaderLine.h"
#include "DrawGuiUtil.h"
#include "MDIViewPage.h"
#include "PreferencesGui.h"
#include "QGILeaderLine.h"
#include "QGIView.h"
#include "QGSPage.h"
#include "QGTracker.h"
#include "Rez.h"
#include "ViewProviderLeader.h"
#include "ViewProviderPage.h"


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

//ctor for edit
TaskLeaderLine::TaskLeaderLine(TechDrawGui::ViewProviderLeader* leadVP) :
    ui(new Ui_TaskLeaderLine),
    m_tracker(nullptr),
    m_line(leadVP->getObject()),
    m_createMode(false),
    m_trackerMode(QGTracker::None),
    m_saveContextPolicy(Qt::DefaultContextMenu),
    m_inProgressLock(false),
    m_qgLine(nullptr),
    m_btnOK(nullptr),
    m_btnCancel(nullptr),
    m_pbTrackerState(TRACKEREDIT),
    m_saveX(0.0),
    m_saveY(0.0)
{
    //existence of leadVP is guaranteed by caller being ViewProviderLeaderLine.setEdit

    // Each change a step of its own with PerViewEdit on, so the edit may
    // run beside another view's (docs/HandsOnQueue.md entry 232)
    m_steps = new Gui::EditSteps(leadVP, this);

    auto line = leadVP->getFeature();
    auto page = line->findParentPage();
    // port of upstream 554041749a: fail the edit, not leave a half-built panel
    if (!page) {
        THROWM(Base::RuntimeError, "TaskLeaderLine - Parent page not found")
    }
    m_page = page;
    auto base = dynamic_cast<TechDraw::DrawView*>(line->LeaderParent.getValue());
    if (base) {
        m_base = base;
    }

    //TODO: when/if leaders are allowed to be parented to Page, check for base will be removed
    if (!base) {
        Base::Console().Error("TaskLeaderLine - bad parameters (2).  Can not proceed.\n");
        return;
    }

    ui->setupUi(this);

    setUiEdit();

    m_attachPoint = Rez::guiX(Base::Vector3d(line->X.getValue(),
                                            -line->Y.getValue(),
                                             0.0));

    connect(ui->pbTracker, &QPushButton::clicked,
            this, &TaskLeaderLine::onTrackerClicked);
    connect(ui->pbCancelEdit, &QPushButton::clicked,
            this, &TaskLeaderLine::onCancelEditClicked);
    ui->pbCancelEdit->setEnabled(false);

    saveState();

    m_trackerMode = QGTracker::TrackerMode::Line;
    if (auto window = getWindow()) {
        m_saveContextPolicy = window->contextMenuPolicy();
    }
}

//ctor for creation
TaskLeaderLine::TaskLeaderLine(TechDraw::DrawView* baseFeat,
                               TechDraw::DrawPage* page) :
    ui(new Ui_TaskLeaderLine),
    m_tracker(nullptr),
    m_base(baseFeat),
    m_page(page),
    m_createMode(true),
    m_trackerMode(QGTracker::None),
    m_saveContextPolicy(Qt::DefaultContextMenu),
    m_inProgressLock(false),
    m_qgLine(nullptr),
    m_btnOK(nullptr),
    m_btnCancel(nullptr),
    m_pbTrackerState(TRACKERPICK),
    m_saveX(0.0),
    m_saveY(0.0)
{
    //existence of basePage and baseFeat is checked in CmdTechDrawLeaderLine (CommandAnnotate.cpp)

    ui->setupUi(this);

    setUiPrimary();

    connect(ui->pbTracker, &QPushButton::clicked,
            this, &TaskLeaderLine::onTrackerClicked);
    connect(ui->pbCancelEdit, &QPushButton::clicked,
            this, &TaskLeaderLine::onCancelEditClicked);
    ui->pbCancelEdit->setEnabled(false);

    m_trackerMode = QGTracker::TrackerMode::Line;
    if (auto window = getWindow()) {
        m_saveContextPolicy = window->contextMenuPolicy();
    }
}

TechDraw::DrawLeaderLine* TaskLeaderLine::getLine() const
{
    return dynamic_cast<TechDraw::DrawLeaderLine*>(m_line.getObject());
}

ViewProviderLeader* TaskLeaderLine::getLineView() const
{
    auto line = getLine();
    return line ? dynamic_cast<ViewProviderLeader*>(QGIView::getViewProvider(line)) : nullptr;
}

TechDraw::DrawView* TaskLeaderLine::getBase() const
{
    return dynamic_cast<TechDraw::DrawView*>(m_base.getObject());
}

TechDraw::DrawPage* TaskLeaderLine::getPage() const
{
    return dynamic_cast<TechDraw::DrawPage*>(m_page.getObject());
}

ViewProviderPage* TaskLeaderLine::getPageView() const
{
    auto page = getPage();
    return page ? dynamic_cast<ViewProviderPage*>(
               Gui::Application::Instance->getViewProvider(page))
                : nullptr;
}

QGSPage* TaskLeaderLine::getScene() const
{
    auto vpp = getPageView();
    return vpp ? vpp->getQGSPage() : nullptr;
}

MDIViewPage* TaskLeaderLine::getWindow() const
{
    auto vpp = getPageView();
    return vpp ? vpp->getMDIViewPage() : nullptr;
}

void TaskLeaderLine::restoreContextMenu()
{
    if (auto window = getWindow()) {
        window->setContextMenuPolicy(m_saveContextPolicy);
    }
}

bool TaskLeaderLine::holdsTransaction() const
{
    return !m_steps || !m_steps->isOn();
}

void TaskLeaderLine::saveState()
{
    if (auto line = getLine()) {
        m_savePoints = line->WayPoints.getValues();
        m_saveX = line->X.getValue();
        m_saveY = line->Y.getValue();
    }
}

void TaskLeaderLine::restoreState()
{
    if (auto line = getLine()) {
        line->WayPoints.setValues(m_savePoints);
        line->X.setValue(m_saveX);
        line->Y.setValue(m_saveY);
    }
}

void TaskLeaderLine::updateTask()
{
//    blockUpdate = true;

//    blockUpdate = false;
}

void TaskLeaderLine::changeEvent(QEvent *event)
{
    if (event->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}

void TaskLeaderLine::setUiPrimary()
{
//    Base::Console().Message("TTL::setUiPrimary()\n");
    enableVPUi(true);
    setWindowTitle(QObject::tr("New Leader Line"));

    if (auto base = getBase()) {
        std::string baseName = base->getNameInDocument();
        ui->tbBaseView->setText(Base::Tools::fromStdString(baseName));
    }

    ui->pbTracker->setText(tr("Pick points"));
    if (getWindow()) {
        ui->pbTracker->setEnabled(true);
        ui->pbCancelEdit->setEnabled(true);
    } else {
        ui->pbTracker->setEnabled(false);
        ui->pbCancelEdit->setEnabled(false);
    }

    DrawGuiUtil::loadArrowBox(ui->cboxStartSym);
    int aStyle = getPrefArrowStyle();
    ui->cboxStartSym->setCurrentIndex(aStyle);

    DrawGuiUtil::loadArrowBox(ui->cboxEndSym);
    ui->cboxEndSym->setCurrentIndex(TechDraw::ArrowType::NONE);

    ui->dsbWeight->setUnit(Base::Unit::Length);
    ui->dsbWeight->setMinimum(0);
    ui->dsbWeight->setValue(prefWeight());

    ui->cpLineColor->setColor(prefLineColor().asValue<QColor>());
}

//switch widgets related to ViewProvider on/off
//there is no ViewProvider until some time after feature is created.
void TaskLeaderLine::enableVPUi(bool enable)
{
    ui->cpLineColor->setEnabled(enable);
    ui->dsbWeight->setEnabled(enable);
    ui->cboxStyle->setEnabled(enable);
}

void TaskLeaderLine::setUiEdit()
{
//    Base::Console().Message("TTL::setUiEdit()\n");
    enableVPUi(true);
    setWindowTitle(QObject::tr("Edit Leader Line"));

    if (auto line = getLine()) {
        std::string baseName = line->LeaderParent.getValue()->getNameInDocument();
        ui->tbBaseView->setText(Base::Tools::fromStdString(baseName));

        DrawGuiUtil::loadArrowBox(ui->cboxStartSym);
        ui->cboxStartSym->setCurrentIndex(line->StartSymbol.getValue());
        connect(ui->cboxStartSym, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskLeaderLine::onStartSymbolChanged);
        DrawGuiUtil::loadArrowBox(ui->cboxEndSym);
        ui->cboxEndSym->setCurrentIndex(line->EndSymbol.getValue());
        connect(ui->cboxEndSym, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskLeaderLine::onEndSymbolChanged);

        ui->pbTracker->setText(tr("Edit points"));
        if (getWindow()) {
            ui->pbTracker->setEnabled(true);
            ui->pbCancelEdit->setEnabled(true);
        } else {
            ui->pbTracker->setEnabled(false);
            ui->pbCancelEdit->setEnabled(false);
        }
    }

    if (auto vp = getLineView()) {
        ui->cpLineColor->setColor(vp->Color.getValue().asValue<QColor>());
        ui->dsbWeight->setValue(vp->LineWidth.getValue());
        ui->cboxStyle->setCurrentIndex(vp->LineStyle.getValue());
    }
    connect(ui->cpLineColor, &ColorButton::changed, this, &TaskLeaderLine::onColorChanged);
    ui->dsbWeight->setMinimum(0);
    connect(ui->dsbWeight, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskLeaderLine::onLineWidthChanged);
    connect(ui->cboxStyle, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskLeaderLine::onLineStyleChanged);
}

void TaskLeaderLine::recomputeFeature()
{
    if (auto line = getLine()) {
        line->getDocument()->recomputeFeature(line);
    }
}

void TaskLeaderLine::onStartSymbolChanged()
{
    if (auto line = getLine()) {
        line->StartSymbol.setValue(ui->cboxStartSym->currentIndex());
        recomputeFeature();
    }
}

void TaskLeaderLine::onEndSymbolChanged()
{
    if (auto line = getLine()) {
        line->EndSymbol.setValue(ui->cboxEndSym->currentIndex());
        recomputeFeature();
    }
}

void TaskLeaderLine::onColorChanged()
{
    if (auto vp = getLineView()) {
        App::Color ac;
        ac.setValue<QColor>(ui->cpLineColor->color());
        vp->Color.setValue(ac);
        recomputeFeature();
    }
}

void TaskLeaderLine::onLineWidthChanged()
{
    if (auto vp = getLineView()) {
        vp->LineWidth.setValue(ui->dsbWeight->rawValue());
        recomputeFeature();
    }
}

void TaskLeaderLine::onLineStyleChanged()
{
    if (auto vp = getLineView()) {
        vp->LineStyle.setValue(ui->cboxStyle->currentIndex());
        recomputeFeature();
    }
}


//******************************************************************************
void TaskLeaderLine::createLeaderFeature(std::vector<Base::Vector3d> converted)
{
//    Base::Console().Message("TTL::createLeaderFeature()\n");
    auto page = getPage();
    if (!page) {
        return;
    }
    const std::string objectName{"LeaderLine"};
    std::string m_leaderName = page->getDocument()->getUniqueObjectName(objectName.c_str());
    m_leaderType = "TechDraw::DrawLeaderLine";

    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Create Leader"));
    try {
        Gui::cmdAppDocument(page,std::ostringstream() << "addObject('" << m_leaderType << "','" << m_leaderName << "')");
        App::DocumentObject* obj = page->getDocument()->getObject(m_leaderName.c_str());
        if (!obj) {
            THROWM(Base::RuntimeError, "TaskLeaderLine - new markup object not found")
        }
        Gui::cmdAppObjectArgs(obj, "translateLabel('DrawLeaderLine', 'LeaderLine', '%s')", m_leaderName, m_leaderName);
        Gui::cmdAppObject(page, std::ostringstream() << "addView(" << Gui::Command::getObjectCmd(obj) << ")");
        if (auto base = getBase()) {
            Gui::cmdAppObject(obj, std::ostringstream() << "LeaderParent = " << Gui::Command::getObjectCmd(base));
        }

        if (auto line = dynamic_cast<TechDraw::DrawLeaderLine*>(obj)) {
            m_line = line;
            line->setPosition(Rez::appX(m_attachPoint.x), Rez::appX(- m_attachPoint.y), true);
            if (!converted.empty()) {
                line->WayPoints.setValues(converted);
                if (line->AutoHorizontal.getValue()) {
                    line->adjustLastSegment();
                }
            }
            commonFeatureUpdate();
        }

        if (getLine()) {
            if (auto leadVP = getLineView()) {
                App::Color ac;
                ac.setValue<QColor>(ui->cpLineColor->color());
                leadVP->Color.setValue(ac);
                leadVP->LineWidth.setValue(ui->dsbWeight->rawValue());
                leadVP->LineStyle.setValue(ui->cboxStyle->currentIndex());
            }
        }
    }
    catch (...) {
        // no half-made line, and no step left open for what comes next (register 1470)
        Gui::Command::abortCommand();
        throw;
    }

    Gui::Command::updateActive();
    Gui::Command::commitCommand();

    //trigger claimChildren in tree
    if (auto base = getBase()) {
        base->touch();
    }

    page->touch();

    if (auto line = getLine()) {
        line->requestPaint();
    }
}

void TaskLeaderLine::updateLeaderFeature()
{
//    Base::Console().Message("TTL::updateLeaderFeature()\n");
    auto line = getLine();
    auto vp = getLineView();
    if (!line || !vp) {
        return;
    }
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Edit Leader"));
    //waypoints & x, y are updated by QGILeaderLine (for edits only!)
    commonFeatureUpdate();
    App::Color ac;
    ac.setValue<QColor>(ui->cpLineColor->color());
    vp->Color.setValue(ac);
    vp->LineWidth.setValue(ui->dsbWeight->rawValue());
    vp->LineStyle.setValue(ui->cboxStyle->currentIndex());

    Gui::Command::updateActive();
    Gui::Command::commitCommand();

    if (auto base = getBase()) {
        base->requestPaint();
    }
    line->requestPaint();
}

void TaskLeaderLine::commonFeatureUpdate()
{
    int start = ui->cboxStartSym->currentIndex();
    int end   = ui->cboxEndSym->currentIndex();
    if (auto line = getLine()) {
        line->StartSymbol.setValue(start);
        line->EndSymbol.setValue(end);
    }
}

void TaskLeaderLine::removeFeature()
{
//    Base::Console().Message("TTL::removeFeature()\n");
    auto line = getLine();
    if (!line)
        return;
    if (m_createMode) {
        try {
            if (auto page = getPage()) {
                FCMD_OBJ_CMD(page,"removeView("
                        << Gui::Command::getObjectCmd(line) << ")");
            }
            FCMD_OBJ_DOC_CMD(line,"removeObject('" << line->getNameInDocument() << "')");
        }
        catch (...) {
            Base::Console().Message("TTL::removeFeature - failed to delete feature\n");
            return;
        }
    } else {
        if (Gui::Command::hasPendingCommand()) {
            std::vector<std::string> undos = Gui::Application::Instance->activeDocument()->getUndoVector();
            Gui::Application::Instance->activeDocument()->undo(1);
        }
    }
}

//********** Tracker routines *******************************************************************
void TaskLeaderLine::onTrackerClicked(bool clicked)
{
    Q_UNUSED(clicked);
//    Base::Console().Message("TTL::onTrackerClicked() m_pbTrackerState: %d\n",
//                            m_pbTrackerState);
    auto window = getWindow();
    if (!window) {
        Base::Console().Message("TLL::onTrackerClicked - no Mdi, no Tracker!\n");
        return;
    }

    if ( (m_pbTrackerState == TRACKERSAVE) &&
         (getCreateMode())  ){
        if (m_tracker) {
            m_tracker->terminateDrawing();
        }
        m_pbTrackerState = TRACKERPICK;
        ui->pbTracker->setText(tr("Pick Points"));
        ui->pbCancelEdit->setEnabled(false);
        enableTaskButtons(true);

        setEditCursor(Qt::ArrowCursor);
        return;
    } else  if ( (m_pbTrackerState == TRACKERSAVE) &&
                 (!getCreateMode()) ) {                //edit mode
        if (m_qgLine) {
            m_qgLine->closeEdit();
        }
        m_pbTrackerState = TRACKERPICK;
        ui->pbTracker->setText(tr("Edit Points"));
        ui->pbCancelEdit->setEnabled(false);
        enableTaskButtons(true);

        setEditCursor(Qt::ArrowCursor);
        return;
    }

    //TRACKERPICK or TRACKEREDIT
    if (getCreateMode()) {
        m_inProgressLock = true;
        m_saveContextPolicy = window->contextMenuPolicy();
        window->setContextMenuPolicy(Qt::PreventContextMenu);
        m_trackerMode = QGTracker::TrackerMode::Line;
        setEditCursor(Qt::CrossCursor);
        startTracker();

        QString msg = tr("Pick a starting point for leader line");
        getMainWindow()->statusBar()->show();
        Gui::getMainWindow()->showMessage(msg, 3000);
        ui->pbTracker->setText(tr("Save Points"));
        ui->pbTracker->setEnabled(true);
        ui->pbCancelEdit->setEnabled(true);
        m_pbTrackerState = TRACKERSAVE;
        enableTaskButtons(false);
    } else {    //edit mode
        auto line = getLine();
        if (!line) {
            return;
        }
        m_trackerPoints = line->WayPoints.getValues();
        if (!m_trackerPoints.empty()) {    //regular edit session
            m_inProgressLock = true;
            m_saveContextPolicy = window->contextMenuPolicy();
            window->setContextMenuPolicy(Qt::PreventContextMenu);
            QGIView* qgiv = getScene()->findQViewForDocObj(line);
            QGILeaderLine* qgLead = dynamic_cast<QGILeaderLine*>(qgiv);

            if (!qgLead) {
                //tarfu
                Base::Console().Error("TaskLeaderLine - can't find leader graphic\n");
                //now what? throw will generate "unknown unhandled exception"
            } else {
                m_qgLine = qgLead;
                connect(qgLead, &QGILeaderLine::editComplete,
                this, &TaskLeaderLine::onPointEditComplete);
                qgLead->startPathEdit();
                QString msg = tr("Click and drag markers to adjust leader line");
                getMainWindow()->statusBar()->show();
                Gui::getMainWindow()->showMessage(msg, 3000);
                ui->pbTracker->setText(tr("Save changes"));
                ui->pbTracker->setEnabled(true);
                ui->pbCancelEdit->setEnabled(true);
                m_pbTrackerState = TRACKERSAVE;
                enableTaskButtons(false);
            }
        } else { // need to recreate leaderline
            m_inProgressLock = true;
            m_saveContextPolicy = window->contextMenuPolicy();
            window->setContextMenuPolicy(Qt::PreventContextMenu);
            m_trackerMode = QGTracker::TrackerMode::Line;
            setEditCursor(Qt::CrossCursor);
            startTracker();

            QString msg = tr("Pick a starting point for leader line");
            getMainWindow()->statusBar()->show();
            Gui::getMainWindow()->showMessage(msg, 3000);
            ui->pbTracker->setText(tr("Save changes"));
            ui->pbTracker->setEnabled(true);
            ui->pbCancelEdit->setEnabled(true);
            m_pbTrackerState = TRACKERSAVE;
            enableTaskButtons(false);
        }
    }
}

void TaskLeaderLine::startTracker()
{
//    Base::Console().Message("TTL::startTracker()\n");
    if (!getScene())
        return;
    if (m_trackerMode == QGTracker::TrackerMode::None)
        return;

    if (!m_tracker) {
        m_tracker = new QGTracker(getScene(), m_trackerMode);
        QObject::connect(
            m_tracker, &QGTracker::drawingFinished,
            this     , &TaskLeaderLine::onTrackerFinished
           );
    } else {
        //this is too harsh. but need to avoid restarting process
        THROWM(Base::RuntimeError, "TechDrawNewLeader - tracker already active\n")
    }
    setEditCursor(Qt::CrossCursor);
    QString msg = tr("Left click to set a point");
    Gui::getMainWindow()->statusBar()->show();
    Gui::getMainWindow()->showMessage(msg, 3000);
}

void TaskLeaderLine::onTrackerFinished(std::vector<QPointF> pts, QGIView* qgParent)
{
    //in this case, we already know who the parent is.  We don't need QGTracker to tell us.
    (void) qgParent;
//    Base::Console().Message("TTL::onTrackerFinished() - parent: %X\n", qgParent);
    if (pts.empty()) {
        Base::Console().Error("TaskLeaderLine - no points available\n");
        return;
    }

    if (QGIView* parent = findParentQGIV()) {
        double scale = parent->getScale();
        QPointF mapped = parent->mapFromScene(pts.front()) / scale;
        m_attachPoint = Base::Vector3d(mapped.x(), mapped.y(), 0.0);
        trackerPointsFromQPoints(pts);
    } else {
        Base::Console().Message("TTL::onTrackerFinished - can't find parent graphic!\n");
        //blow up!?
        THROWM(Base::RuntimeError, "TaskLeaderLine - can not find parent graphic")
    }

    QString msg = tr("Press OK or Cancel to continue");
    getMainWindow()->statusBar()->show();
    Gui::getMainWindow()->showMessage(msg, 3000);
    enableTaskButtons(true);

    m_tracker->sleep(true);
    m_inProgressLock = false;
    ui->pbTracker->setEnabled(false);
    ui->pbCancelEdit->setEnabled(false);
    enableTaskButtons(true);
    setEditCursor(Qt::ArrowCursor);
}

void TaskLeaderLine::removeTracker()
{
//    Base::Console().Message("TTL::removeTracker()\n");
    if (m_tracker && m_tracker->scene()) {
        m_tracker->scene()->removeItem(m_tracker);
        delete m_tracker;
    }
}

void TaskLeaderLine::onCancelEditClicked(bool clicked)
{
    Q_UNUSED(clicked);
//    Base::Console().Message("TTL::onCancelEditClicked() m_pbTrackerState: %d\n",
//                            m_pbTrackerState);
    abandonEditSession();
    if (auto line = getLine()) {
        line->requestPaint();
    }

    m_pbTrackerState = TRACKEREDIT;
    ui->pbTracker->setText(tr("Edit points"));
    ui->pbCancelEdit->setEnabled(false);
    enableTaskButtons(true);

    m_inProgressLock = false;
    setEditCursor(Qt::ArrowCursor);
}

QGIView* TaskLeaderLine::findParentQGIV()
{
    auto base = getBase();
    if (!base)
        return nullptr;

    Gui::ViewProvider* gvp = QGIView::getViewProvider(base);
    ViewProviderDrawingView* vpdv = dynamic_cast<ViewProviderDrawingView*>(gvp);
    if (!vpdv)
        return nullptr;

    return vpdv->getQView();;
}

void TaskLeaderLine::setEditCursor(QCursor cursor)
{
    if (QGIView* qgivBase = findParentQGIV()) {
        qgivBase->setCursor(cursor);
    }
}

//from 1:1 scale scene QPointF to zero origin Vector3d points
void TaskLeaderLine::trackerPointsFromQPoints(std::vector<QPointF> pts)
{
//    Base::Console().Message("TTL::trackerPointsFromQPoints(%d)\n", pts.size());
    m_trackerPoints.clear();
    for (auto& p: pts) {
        QPointF mapped = p - pts.front();
        Base::Vector3d convert(mapped.x(), mapped.y(), 0.0);
        m_trackerPoints.push_back(convert);
    }
}

//******************************************************************************
//void TaskLeaderLine::onPointEditComplete(std::vector<QPointF> pts, QGIView* parent)
void TaskLeaderLine::onPointEditComplete()
{
//    Base::Console().Message("TTL::onPointEditComplete()\n");
    m_inProgressLock = false;

    m_pbTrackerState = TRACKEREDIT;
    ui->pbTracker->setText(tr("Edit points"));
    ui->pbTracker->setEnabled(true);
    ui->pbCancelEdit->setEnabled(true);
    enableTaskButtons(true);
}

void TaskLeaderLine::abandonEditSession()
{
//    Base::Console().Message("TTL::abandonEditSession()\n");
    if (m_qgLine) {
        m_qgLine->abandonEdit();
    }
    QString msg = tr("In progress edit abandoned. Start over.");
    getMainWindow()->statusBar()->show();
    Gui::getMainWindow()->showMessage(msg, 4000);

    m_pbTrackerState = TRACKEREDIT;
    ui->pbTracker->setText(tr("Edit points"));
    enableTaskButtons(true);
    ui->pbTracker->setEnabled(true);
    ui->pbCancelEdit->setEnabled(false);

    setEditCursor(Qt::ArrowCursor);
}

void TaskLeaderLine::saveButtons(QPushButton* btnOK,
                             QPushButton* btnCancel)
{
    m_btnOK = btnOK;
    m_btnCancel = btnCancel;
}

void TaskLeaderLine::enableTaskButtons(bool enable)
{
    m_btnOK->setEnabled(enable);
    m_btnCancel->setEnabled(enable);
}

int TaskLeaderLine::getPrefArrowStyle()
{
    return PreferencesGui::dimArrowStyle();
}

double TaskLeaderLine::prefWeight() const
{
    return TechDraw::LineGroup::getDefaultWidth("Thin");
}

App::Color TaskLeaderLine::prefLineColor()
{
    return PreferencesGui::leaderColor();
}

//******************************************************************************

std::vector<App::DocumentObjectT> TaskLeaderLine::standsOn() const
{
    return {m_page, m_base, m_line};
}

bool TaskLeaderLine::accept()
{
//    Base::Console().Message("TTL::accept()\n");
    if (m_inProgressLock) {
        //accept() button shouldn't be available if there is an edit in progress.
        abandonEditSession();
        removeTracker();
        return true;
    }

    App::Document* doc = m_page.getDocument();
    if (!doc || !Gui::Application::Instance->getDocument(doc)) {
        return false;
    }

    if (!getCreateMode())  {
//        removeTracker();
        updateLeaderFeature();
    } else {
//        removeTracker();
        createLeaderFeature(m_trackerPoints);
    }
    m_trackerMode = QGTracker::TrackerMode::None;
    removeTracker();

    Gui::Command::updateActive();
    if (m_steps && m_steps->isOn()) {
        // This edit, of the several there may be
        m_steps->close();
        m_steps->endEdit();
    }
    else {
        Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    }

    restoreContextMenu();

    return true;
}

bool TaskLeaderLine::reject()
{
    if (m_inProgressLock) {
//        Base::Console().Message("TTL::reject - edit in progress!!\n");
        //reject() button shouldn't be available if there is an edit in progress.
        abandonEditSession();
        removeTracker();
        return false;
    }

    App::Document* doc = m_page.getDocument();
    if (!doc || !Gui::Application::Instance->getDocument(doc)) {
        return false;
    }

    if (m_steps && m_steps->isOn()) {
        // Its own steps taken back -- the points, the symbols, the line --
        // and no other view's
        m_trackerMode = QGTracker::TrackerMode::None;
        removeTracker();
        m_steps->reject();
        if (auto line = getLine()) {
            line->recomputeFeature();
        }
        restoreContextMenu();
        return false;
    }

    if (getCreateMode() && getLine())  {
        removeFeature();
    }
    else  {
        restoreState();
    }

    m_trackerMode = QGTracker::TrackerMode::None;
    removeTracker();

    //make sure any dangling objects are cleaned up
    Gui::Command::doCommand(Gui::Command::Gui, "App.activeDocument().recompute()");
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");

    restoreContextMenu();

    return false;
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgLeaderLine::TaskDlgLeaderLine(TechDraw::DrawView* baseFeat,
                                     TechDraw::DrawPage* page)
    : TaskDialog()
{
    widget  = new TaskLeaderLine(baseFeat, page);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_LeaderLine"),
                                             widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}

TaskDlgLeaderLine::TaskDlgLeaderLine(TechDrawGui::ViewProviderLeader* leadVP)
    : TaskDialog()
{
    widget  = new TaskLeaderLine(leadVP);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_LeaderLine"),
                                             widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}

TaskDlgLeaderLine::~TaskDlgLeaderLine()
{
}

void TaskDlgLeaderLine::update()
{
//    widget->updateTask();
}

void TaskDlgLeaderLine::modifyStandardButtons(QDialogButtonBox* box)
{
    QPushButton* btnOK = box->button(QDialogButtonBox::Ok);
    QPushButton* btnCancel = box->button(QDialogButtonBox::Cancel);
    widget->saveButtons(btnOK, btnCancel);
}

//==== calls from the TaskView ===============================================================
void TaskDlgLeaderLine::open()
{
}

void TaskDlgLeaderLine::clicked(int)
{
}

bool TaskDlgLeaderLine::accept()
{
    widget->accept();
    return true;
}

bool TaskDlgLeaderLine::reject()
{
    widget->reject();
    return true;
}

bool TaskDlgLeaderLine::holdsTransaction() const
{
    return widget->holdsTransaction();
}

#include <Mod/TechDraw/Gui/moc_TaskLeaderLine.cpp>
