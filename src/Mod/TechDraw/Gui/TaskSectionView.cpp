/***************************************************************************
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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

#include <Mod/TechDraw/App/TechDrawParams.h>
#ifndef _PreComp_
#include <QApplication>
#include <QMessageBox>
#include <cmath>
#endif// #ifndef _PreComp_

#include "Widgets/CompassWidget.h"
#include "Widgets/VectorEditWidget.h"
#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/BitmapFactory.h>
#include <Gui/CommandT.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection.h>
#include <Gui/Tools.h>
#include <Gui/ViewProvider.h>
#include <Gui/WaitCursor.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/DrawViewSection.h>

// clang-format off
#include "ui_TaskSectionView.h"
#include "DrawGuiUtil.h"
#include "TaskSectionView.h"
// clang-format on


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

//ctor for create
TaskSectionView::TaskSectionView(TechDraw::DrawViewPart* base) :
    ui(new Ui_TaskSectionView),
    m_base(base),
    m_dirName(""),
    m_createMode(true),
    m_applyDeferred(0),
    m_directionIsSet(false),
    m_modelIsDirty(false),
    m_scaleEdited(false)
{
    //existence of base is guaranteed by CmdTechDrawSectionView (Command.cpp)

    m_sectionName = std::string();

    m_saveBaseName = m_base->getNameInDocument();
    // a view on no page: fail the edit, not dereference its page (port of
    // upstream b0f1918723)
    TechDraw::DrawPage* parentPage = m_base->findParentPage();
    if (!parentPage) {
        THROWM(Base::RuntimeError, "TaskSectionView - Parent page not found")
    }
    m_page = parentPage;
    m_savePageName = parentPage->getNameInDocument();

    ui->setupUi(this);
    setUiPrimary();

    m_applyDeferred = 0;//setting the direction widgets causes an increment of the deferred count,
                        //so we reset the counter and the message.

    init();
}

//ctor for edit
TaskSectionView::TaskSectionView(TechDraw::DrawViewSection* section) :
    ui(new Ui_TaskSectionView),
    m_section(section),
    m_createMode(false),
    m_applyDeferred(0),
    m_directionIsSet(true),
    m_modelIsDirty(false),
    m_scaleEdited(false)
{
    //existence of section is guaranteed by ViewProviderViewSection.setEdit

    // Each change a step of its own with PerViewEdit on, so the edit may
    // run beside another view's (docs/HandsOnQueue.md entry 232)
    m_steps = new Gui::EditSteps(m_section, this);

    m_sectionName = m_section->getNameInDocument();
    App::DocumentObject* newObj = m_section->BaseView.getValue();
    m_base = dynamic_cast<TechDraw::DrawViewPart*>(newObj);
    if (!newObj || !m_base) {
        THROWM(Base::RuntimeError, "TaskSectionView - BaseView not found")
    }

    m_saveBaseName = m_base->getNameInDocument();
    // a view on no page: fail the edit, not dereference its page (port of
    // upstream b0f1918723)
    TechDraw::DrawPage* parentPage = m_base->findParentPage();
    if (!parentPage) {
        THROWM(Base::RuntimeError, "TaskSectionView - Parent page not found")
    }
    m_page = parentPage;
    m_savePageName = parentPage->getNameInDocument();

    ui->setupUi(this);

    m_dirName = m_section->SectionDirection.getValueAsString();
    setUiCommon(m_section->SectionOrigin.getValue());
    setUiEdit();

    m_applyDeferred = 0;//setting the direction widgets causes an increment of the deferred count,
                        //so we reset the counter and the message.
    ui->lPendingUpdates->setText(QString());

    init();
    conn = m_section->signalChanged.connect(boost::bind(&TaskSectionView::setUiEdit, this),
                                            fastsignals::advanced_tag {});
}

App::Document* TaskSectionView::document() const
{
    return m_base.name().getDocument();
}

std::vector<App::DocumentObjectT> TaskSectionView::standsOn() const
{
    return {m_base.name(), m_page.name(), m_section.name()};
}

void TaskSectionView::init()
{
    m_param = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/Mod/TechDraw/General");
    ui->cbLiveUpdate->setChecked(m_param->GetBool("SectionLiveUpdate", true));
    // A new section's step opens with its first change: here, inside the
    // command that opened the panel, it was the command's own, committed as
    // the command ended, and the panel's id then named a closed step
    // (register 514)
    if (!m_createMode) {
        setupTransaction();
    }
    m_timer.setSingleShot(true);
    connect(&m_timer, &QTimer::timeout, this, [this]{apply(true);});
}

void TaskSectionView::setUiPrimary()
{
    //    Base::Console().Message("TSV::setUiPrimary()\n");
    setWindowTitle(QObject::tr("Create Section View"));

    ui->sbScale->setValue(m_base->getScale());
    ui->cmbScaleType->setCurrentIndex(m_base->ScaleType.getValue());

    //Allow or prevent scale changing initially
    if (m_base->ScaleType.isValue("Custom")) {
        ui->sbScale->setEnabled(true);
    }
    else {
        ui->sbScale->setEnabled(false);
    }

    Base::Vector3d origin = m_base->getOriginalCentroid();
    setUiCommon(origin);
    // the first identifier no section or detail of the document has
    ui->leSymbol->setText(QString::fromStdString(
        TechDraw::DrawViewSection::nextFreeSymbol(m_base->getDocument())));

    m_compass->setDialAngle(0.0);
    m_viewDirectionWidget->setValueNoNotify(Base::Vector3d(1.0, 0.0, 0.0));

    //don't allow updates until a direction is picked
    ui->pbUpdateNow->setEnabled(false);
    ui->cbLiveUpdate->setEnabled(false);
    QString msgLiteral =
        QString::fromUtf8(QT_TRANSLATE_NOOP("TaskSectionView", "No direction set"));
    ui->lPendingUpdates->setText(msgLiteral);
}

void TaskSectionView::setUiEdit()
{
    Gui::ChildrenSignalBlocker blocker(this);

    //    Base::Console().Message("TSV::setUiEdit()\n");
    setWindowTitle(QObject::tr("Edit Section View"));
    std::string temp = m_section->SectionSymbol.getValue();
    QString qTemp = Base::Tools::fromStdString(temp);
    ui->leSymbol->setText(qTemp);

    ui->sbScale->setValue(m_section->getScale());
    ui->cmbScaleType->setCurrentIndex(m_section->ScaleType.getValue());
    //Allow or prevent scale changing initially
    if (m_section->ScaleType.isValue("Custom")) {
        ui->sbScale->setEnabled(true);
    }
    else {
        ui->sbScale->setEnabled(false);
    }

    Base::Vector3d origin = m_section->SectionOrigin.getValue();
    ui->sbOrgX->setValue(origin.x);
    ui->sbOrgY->setValue(origin.y);
    ui->sbOrgZ->setValue(origin.z);

    // convert section normal to view angle
    Base::Vector3d sectionNormalVec = m_section->SectionNormal.getValue();
    sectionNormalVec.Normalize();
    Base::Vector3d projectedViewDirection = m_base->projectPoint(sectionNormalVec, false);
    projectedViewDirection.Normalize();
    double viewAngle = atan2(-projectedViewDirection.y, -projectedViewDirection.x);
    m_compass->setDialAngle(viewAngle * 180.0 / M_PI);

    double unitX = cos(viewAngle);
    double unitY = sin(viewAngle);
    Base::Vector3d localUnit(unitX, unitY, 0.0);
    m_viewDirectionWidget->setValueNoNotify(localUnit);
}

void TaskSectionView::setUiCommon(Base::Vector3d origin)
{
    std::string temp = m_base->getNameInDocument();
    QString qTemp = Base::Tools::fromStdString(temp);
    ui->leBaseView->setText(qTemp);

    ui->sbOrgX->setUnit(Base::Unit::Length);
    ui->sbOrgX->setValue(origin.x);
    ui->sbOrgY->setUnit(Base::Unit::Length);
    ui->sbOrgY->setValue(origin.y);
    ui->sbOrgZ->setUnit(Base::Unit::Length);
    ui->sbOrgZ->setValue(origin.z);

    enableAll(false);

    connect(ui->leSymbol, &QLineEdit::editingFinished, this, &TaskSectionView::onIdentifierChanged);

    //TODO: use event filter instead of keyboard tracking to capture enter/return keys
    // the UI file uses keyboardTracking = false so that a recomputation
    // will only be triggered when the arrow keys of the spinboxes are used
    //if this is not done, recomputes are triggered on each key press giving
    //unaccceptable UX
    connect(ui->sbScale, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskSectionView::onScaleChanged);
    connect(ui->sbOrgX, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskSectionView::onXChanged);
    connect(ui->sbOrgY, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskSectionView::onYChanged);
    connect(ui->sbOrgZ, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskSectionView::onZChanged);

    connect(ui->cmbScaleType, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskSectionView::scaleTypeChanged);

    connect(ui->pbUp, &QToolButton::clicked, this, &TaskSectionView::onUpClicked);
    connect(ui->pbDown, &QToolButton::clicked, this, &TaskSectionView::onDownClicked);
    connect(ui->pbRight, &QToolButton::clicked, this, &TaskSectionView::onRightClicked);
    connect(ui->pbLeft, &QToolButton::clicked, this, &TaskSectionView::onLeftClicked);

    connect(ui->pbUpdateNow, &QToolButton::clicked, this, &TaskSectionView::updateNowClicked);
    connect(ui->cbLiveUpdate, &QToolButton::clicked, this, &TaskSectionView::liveUpdateClicked);

    m_compass = new CompassWidget(this);
    auto layout = ui->compassLayout;
    layout->addWidget(m_compass);
    connect(m_compass, &CompassWidget::angleChanged, this, &TaskSectionView::slotChangeAngle);

    m_viewDirectionWidget = new VectorEditWidget(this);
    m_viewDirectionWidget->setLabel(QObject::tr("Current View Direction"));
    m_viewDirectionWidget->setToolTip(QObject::tr("The view direction in BaseView coordinates"));
    auto editLayout = ui->viewDirectionLayout;
    editLayout->addWidget(m_viewDirectionWidget);
    connect(m_viewDirectionWidget, &VectorEditWidget::valueChanged, this,
            &TaskSectionView::slotViewDirectionChanged);
}

//the VectorEditWidget reports a change in direction
void TaskSectionView::slotViewDirectionChanged(Base::Vector3d newDirection)
{
    //    Base::Console().Message("TSV::slotViewDirectionChanged(%s)\n",
    //                            DrawUtil::formatVector(newDirection).c_str());
    Base::Vector3d projectedViewDirection = m_base->projectPoint(newDirection, false);
    projectedViewDirection.Normalize();
    double viewAngle = atan2(projectedViewDirection.y, projectedViewDirection.x);
    m_compass->setDialAngle(viewAngle * 180.0 / M_PI);
    checkAll(false);
    applyAligned();
}

//the CompassWidget reports that the view direction angle has changed
void TaskSectionView::slotChangeAngle(double newAngle)
{
    //    Base::Console().Message("TSV::slotChangeAngle(%.3f)\n", newAngle);
    double angleRadians = newAngle * M_PI / 180.0;
    double unitX = cos(angleRadians);
    double unitY = sin(angleRadians);
    Base::Vector3d localUnit(unitX, unitY, 0.0);
    m_viewDirectionWidget->setValueNoNotify(localUnit);
    checkAll(false);
    applyAligned();
}

//preset view directions
void TaskSectionView::onUpClicked()
{
    //    Base::Console().Message("TSV::onUpClicked()\n");
    checkAll(false);
    m_compass->setToNorth();
    m_viewDirectionWidget->setValueNoNotify(Base::Vector3d(0.0, 1.0, 0.0));
    applyAligned();
}

void TaskSectionView::onDownClicked()
{
    //    Base::Console().Message("TSV::onDownClicked()\n");
    checkAll(false);
    m_compass->setToSouth();
    m_viewDirectionWidget->setValueNoNotify(Base::Vector3d(0.0, -1.0, 0.0));
    applyAligned();
}

void TaskSectionView::onLeftClicked()
{
    //    Base::Console().Message("TSV::onLeftClicked()\n");
    checkAll(false);
    m_compass->setToWest();
    m_viewDirectionWidget->setValueNoNotify(Base::Vector3d(-1.0, 0.0, 0.0));
    applyAligned();
}

void TaskSectionView::onRightClicked()
{
    //    Base::Console().Message("TSV::onRightClicked()\n");
    checkAll(false);
    m_compass->setToEast();
    m_viewDirectionWidget->setValueNoNotify(Base::Vector3d(1.0, 0.0, 0.0));
    applyAligned();
}

void TaskSectionView::onIdentifierChanged()
{
    checkAll(false);
    apply();
}

void TaskSectionView::onScaleChanged()
{
    m_scaleEdited = true;
    checkAll(false);
    apply();

}

//SectionOrigin changed
void TaskSectionView::onXChanged()
{
    checkAll(false);
    apply();
}
void TaskSectionView::onYChanged()
{
    checkAll(false);
    apply();
}
void TaskSectionView::onZChanged()
{
    checkAll(false);
    apply();
}

void TaskSectionView::scaleTypeChanged(int index)
{
    if (index == 0) {
        // Page Scale Type
        ui->sbScale->setEnabled(false);
        if (m_base->findParentPage()) {
            ui->sbScale->setValue(m_base->findParentPage()->Scale.getValue());
            ui->sbScale->setEnabled(false);
        }
    }
    else if (index == 1) {
        // Automatic Scale Type
        ui->sbScale->setEnabled(false);
        if (m_section) {
            ui->sbScale->setValue(m_section->autoScale());
        }
    }
    else if (index == 2) {
        // Custom Scale Type
        ui->sbScale->setEnabled(true);
        if (m_section) {
            ui->sbScale->setValue(m_section->Scale.getValue());
            ui->sbScale->setEnabled(true);
        }
    }
    else {
        return;
    }
}

void TaskSectionView::checkAll(bool check)
{
    ui->pbUp->setChecked(check);
    ui->pbDown->setChecked(check);
    ui->pbRight->setChecked(check);
    ui->pbLeft->setChecked(check);
}

void TaskSectionView::enableAll(bool enable)
{
    ui->leSymbol->setEnabled(enable);
    ui->sbScale->setEnabled(enable);
    ui->sbOrgX->setEnabled(enable);
    ui->sbOrgY->setEnabled(enable);
    ui->sbOrgZ->setEnabled(enable);
    ui->cmbScaleType->setEnabled(enable);
    QString qScaleType = ui->cmbScaleType->currentText();
    //Allow or prevent scale changing initially
    if (qScaleType == QString::fromUtf8("Custom")) {
        ui->sbScale->setEnabled(true);
    }
    else {
        ui->sbScale->setEnabled(false);
    }
}

void TaskSectionView::liveUpdateClicked() {
    m_param->SetBool("SectionLiveUpdate", ui->cbLiveUpdate->isChecked());
    apply(true);
}

void TaskSectionView::updateNowClicked() { apply(true); }

//******************************************************************************
bool TaskSectionView::apply(bool forceUpdate)
{
    // OK or Cancel has run: what comes after -- the Identifier's focus-out
    // editingFinished as the panel closes, the live update's timer -- is not
    // the panel's to apply. It opened a second "Create Section View" step
    // after accept() had closed the panel's (register 726)
    if (m_done) {
        m_timer.stop();
        return false;
    }
    //    Base::Console().Message("TSV::apply() - liveUpdate: %d force: %d deferred: %d\n",
    //                            ui->cbLiveUpdate->isChecked(), forceUpdate, m_applyDeferred);
    if (!forceUpdate) {
        if (ui->cbLiveUpdate->isChecked()) {
            m_timer.start(std::max(100L, m_param->GetInt("SectionUpdateDelay", TechDraw::TechDrawParams::defaultSectionUpdateDelay())));
            return false;
        }
        //nothing to do
        m_applyDeferred++;
        QString msgLiteral =
            QString::fromUtf8(QT_TRANSLATE_NOOP("TaskPojGroup", " updates pending"));
        QString msgNumber = QString::number(m_applyDeferred);
        ui->lPendingUpdates->setText(msgNumber + msgLiteral);
        return false;
    }

    m_timer.stop();

    Gui::WaitCursor wc;
    m_modelIsDirty = true;

    if (m_dirName.empty()) {
        //this should never happen
        std::string msg =
            Base::Tools::toStdString(tr("Nothing to apply. No section direction picked yet"));
        Base::Console().Error((msg + "\n").c_str());
        return false;
    }
    if (!m_section) {
        m_section = createSectionView();
    }

    if (isSectionValid()) {
        updateSectionView();
    }
    else {
        failNoObject();
    }

    Gui::Command::updateActive();
    if (isBaseValid()) {
        m_base->requestPaint();
    }

    enableAll(true);
    checkAll(false);

    wc.restoreCursor();
    m_applyDeferred = 0;
    ui->lPendingUpdates->setText(QString());
    return true;
}

void TaskSectionView::applyQuick(std::string dir)
{
    //    Base::Console().Message("TSV::applyQuick(%s)\n", dir.c_str());
    m_dirName = dir;
    enableAll(true);
    apply();
}

void TaskSectionView::applyAligned()
{
    //    Base::Console().Message("TSV::applyAligned()\n");
    m_dirName = "Aligned";
    enableAll(true);
    m_directionIsSet = true;
    ui->pbUpdateNow->setEnabled(true);
    ui->cbLiveUpdate->setEnabled(true);
    apply();
}

//*********************************************************************

TechDraw::DrawViewSection* TaskSectionView::createSectionView(void)
{
    //    Base::Console().Message("TSV::createSectionView()\n");
    if (!isBaseValid()) {
        failNoObject();
        return nullptr;
    }

    setupTransaction();
    if (!m_section) {
        TechDraw::DrawPage* page = m_base->findParentPage();
        if (!page) {
            THROWM(Base::RuntimeError, "TaskSectionView - no page found")
        }

        const std::string objectName("SectionView");
        m_sectionName = m_base->getDocument()->getUniqueObjectName(objectName.c_str());
        Gui::cmdAppDocument(m_base, std::ostringstream() 
                << "addObject('TechDraw::DrawViewSection','" << m_sectionName << "')");
        App::DocumentObject* newObj = m_base->getDocument()->getObject(m_sectionName.c_str());
        m_section = Base::freecad_dynamic_cast<TechDraw::DrawViewSection>(newObj);
        if (!newObj || !m_section) {
            THROWM(Base::RuntimeError, "TaskSectionView - new section object not found")
        }

        // section labels (Section A-A) are not unique, and are not the same as the object name (SectionView)
        // we pluck the generated suffix from the object name and append it to "Section" to generate
        // unique Labels
        applyIdentifier(m_section, Base::Tools::toStdString(ui->leSymbol->text()));


        Gui::cmdAppObjectArgs(page, "addView(%s)", Gui::Command::getObjectCmd(m_section));
        Gui::cmdAppObjectArgs(m_section, "BaseView = %s", Gui::Command::getObjectCmd(m_base));
        Gui::cmdAppObjectArgs(m_section, "Source = %s.Source", Gui::Command::getObjectCmd(m_base));
        Gui::cmdAppObjectArgs(m_section, "SectionOrigin = FreeCAD.Vector(%.6f, %.6f, %.6f)",
                           ui->sbOrgX->value().getValue(),
                           ui->sbOrgY->value().getValue(),
                           ui->sbOrgZ->value().getValue());

        if (m_scaleEdited) {
            // user has changed the scale
            Gui::cmdAppObjectArgs(m_section, "Scale = %0.7f", ui->sbScale->value());
        } else {
            // scale is untouched, use value from base view
            Gui::cmdAppObjectArgs(m_section, "Scale = %s.Scale", Gui::Command::getObjectCmd(m_base));
        }

        int scaleType = ui->cmbScaleType->currentIndex();
        Gui::cmdAppObjectArgs(m_section, "ScaleType = %d", scaleType);
        Gui::cmdAppObjectArgs(m_section, "SectionDirection = '%s'", m_dirName);

        Base::Vector3d localUnit = m_viewDirectionWidget->value();
        localUnit.Normalize();
        if (m_dirName == "Aligned") {
            //localUnit is a view direction so we need to reverse it to make a
            //section normal
            m_section->setCSFromBase(localUnit * -1.0);
        }
        else {
            //Note: DirectionName is to be deprecated in the future
            m_section->setCSFromBase(m_dirName.c_str());
        }
        //auto orientation of view relative to base view
        double viewDirectionAngle = m_compass->positiveValue();
        double rotation = requiredRotation(viewDirectionAngle);
        Gui::cmdAppObjectArgs(m_section, "Rotation = %.6f", rotation);
    }
    Gui::Command::updateActive();
    conn = m_section->signalChanged.connect(boost::bind(&TaskSectionView::setUiEdit, this),
                                            fastsignals::advanced_tag {});
    return m_section;
}

void TaskSectionView::updateSectionView()
{
//    Base::Console().Message("TSV::updateSectionView() - m_sectionName: %s\n", m_sectionName.c_str());
    if (!isSectionValid()) {
        failNoObject();
        return;
    }

    setupTransaction();
    if (m_section) {
        Base::ConnectionBlocker blocker(conn);
        Gui::cmdAppObjectArgs(m_section, "SectionDirection = '%s'", m_dirName);
        Gui::cmdAppObjectArgs(m_section, "SectionOrigin = FreeCAD.Vector(%.3f,%.3f,%.3f)",
                           ui->sbOrgX->value().getValue(),
                           ui->sbOrgY->value().getValue(),
                           ui->sbOrgZ->value().getValue());
        applyIdentifier(m_section, Base::Tools::toStdString(ui->leSymbol->text()));

        if (m_scaleEdited) {
            // user has changed the scale
            Gui::cmdAppObjectArgs(m_section, "Scale = %0.7f", ui->sbScale->value());
        } else {
            // scale is untouched, use value from base view
            Gui::cmdAppObjectArgs(m_section, "Scale = %s.Scale", Gui::Command::getObjectCmd(m_base));
        }

        int scaleType = ui->cmbScaleType->currentIndex();
        Gui::cmdAppObjectArgs(m_section, "ScaleType = %d", scaleType);
        Gui::cmdAppObjectArgs(m_section, "SectionDirection = '%s'", m_dirName);
        Base::Vector3d localUnit = m_viewDirectionWidget->value();
        localUnit.Normalize();
        if (m_dirName == "Aligned") {
            //localUnit is a view direction so we need to reverse it to make a
            //section normal
            m_section->setCSFromBase(localUnit * -1.0);
        }
        else {
            //Note: DirectionName is to be deprecated in the future
            m_section->setCSFromBase(m_dirName.c_str());
        }
        //auto orientation of view relative to base view
        double viewDirectionAngle = m_compass->positiveValue();
        double rotation = requiredRotation(viewDirectionAngle);
        Gui::cmdAppObjectArgs(m_section, "Rotation = %.6f", rotation);
    }
    Gui::Command::updateActive();
    setUiEdit();
}

void TaskSectionView::applyIdentifier(TechDraw::DrawViewSection* section,
                                      const std::string& symbol)
{
    if (!section) {
        return;
    }
    // asked before the change: the section relabels itself from a made label
    // (DrawViewSection::onChanged), and the empty-dash "Section001  - " of an
    // older panel is made again here when the identifier stays as it was
    const bool made = section->isAutoLabel(section->SectionSymbol.getValue());
    Gui::cmdAppObjectArgs(section, "SectionSymbol = %s", Base::Tools::pythonLiteral(symbol));
    const std::string label = section->makeAutoLabel(symbol);
    if (made && label != section->Label.getValue()) {
        Gui::cmdAppObjectArgs(section, "Label = %s", Base::Tools::pythonLiteral(label));
    }
}

void TaskSectionView::failNoObject(void)
{
    QString qsectionName = Base::Tools::fromStdString(m_sectionName);
    QString qbaseName = Base::Tools::fromStdString(m_baseName);
    QString msg = tr("Can not continue. Object * %1 or %2 not found.").arg(qsectionName, qbaseName);
    QMessageBox::critical(Gui::getMainWindow(), QObject::tr("Operation Failed"), msg);
    Gui::Control().closeDialog();
}

bool TaskSectionView::isBaseValid()
{
    return m_base.get();
}

bool TaskSectionView::isSectionValid()
{
    return m_section.get();
}

//get required rotation from input angle in [0, 360]
double TaskSectionView::requiredRotation(double inputAngle)
{
    double rotation = inputAngle - 90.0;
    if (rotation == 180.0) {
        //if the view direction is 90/270, then the section is drawn properly and no
        //rotation is needed.  90.0 becomes 0.0, but 270.0 needs special handling.
        rotation = 0.0;
    }
    return rotation;
}

void TaskSectionView::setupTransaction() {
    // A step for what is applied now -- from the panel, or deferred by the
    // live update
    if (m_steps && m_steps->isOn()) {
        m_steps->step();
        return;
    }
    int tid = 0;
    App::GetApplication().getActiveTransaction(&tid);
    if(tid && tid == m_transactionID)
        return;

    // One step for the panel, named for what it does from the start -- the
    // section has no name yet when a new one's panel opens -- and its own id
    // kept, the one the panel's Cancel undoes. The id read before the step
    // was opened was the step before it: Cancel undid one step too many, or
    // none of its own (registers 514, 515)
    std::string n;
    if (m_createMode) {
        n = QT_TRANSLATE_NOOP("Command", "Create Section View");
    }
    else {
        n = QT_TRANSLATE_NOOP("Command", "Edit ");
        n += m_section ? m_section->Label.getValue() : m_sectionName;
    }
    int opened = App::GetApplication().setActiveTransaction(n.c_str());
    if (!opened) {
        // a command's step, renamed, rather than a new one
        App::GetApplication().getActiveTransaction(&opened);
    }

    if(!m_transactionID)
        m_transactionID = opened;
}


//******************************************************************************

bool TaskSectionView::accept()
{
    //    Base::Console().Message("TSV::accept()\n");
    // A field of the panel still holding the keyboard -- an identifier typed
    // and OK pressed with no Tab -- gives up what was typed now, its
    // focus-out applying it in the panel's step: once the panel is done, a
    // focus-out as it closes is not applied (register 726)
    QWidget* focused = QApplication::focusWidget();
    if (focused && isAncestorOf(focused)) {
        focused->clearFocus();
    }
    // Only what is still to be applied: everything again, unchanged, was an
    // undo step of an OK that changed nothing (register 515)
    if (m_timer.isActive() || m_applyDeferred > 0 || !m_section) {
        apply(true);
    }
    m_done = true;
    m_timer.stop();
    if (m_steps && m_steps->isOn()) {
        // This edit, of the several there may be
        m_steps->close();
        m_steps->endEdit();
        return true;
    }
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    // The panel's step, opened by the panel, closed by it: left open, what came
    // after OK went into it -- a drag of the section's line on the page made
    // no step of its own, and Undo did not take it back (register 668)
    if (m_transactionID) {
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid);
        if (tid == m_transactionID) {
            App::GetApplication().closeActiveTransaction(false, m_transactionID);
        }
    }
    return true;
}

bool TaskSectionView::holdsTransaction() const
{
    return !m_steps || !m_steps->isOn();
}

bool TaskSectionView::reject()
{
    m_done = true;
    m_timer.stop();
    // Its own steps taken back, and no other view's
    if (m_steps && m_steps->reject()) {
        Gui::Command::updateActive();
        return false;
    }
    if (m_transactionID) {
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid);
        if (m_transactionID == tid) {
            App::GetApplication().closeActiveTransaction(/*abort*/true);
        }
        else if (App::Document* doc = document()) {
            // Down to its own step, when nothing it stands on is gone. Is
            // something deleted since, that is a step of the user's above it,
            // and stays: only the section goes then (register 1473)
            if (m_base && m_page && (m_section || m_section.name().getObjectName().empty())) {
                doc->undo(m_transactionID);
            }
            else if (m_createMode) {
                DrawGuiUtil::removeMade(m_section, QT_TRANSLATE_NOOP("Command", "Create Section View"));
            }
        }
    }
    Gui::Command::updateActive();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    return false;
}

void TaskSectionView::changeEvent(QEvent* event)
{
    if (event->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgSectionView::TaskDlgSectionView(TechDraw::DrawViewPart* base) : TaskDialog()
{
    widget = new TaskSectionView(base);
    taskbox =
        new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_SectionView"),
                                   widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}

TaskDlgSectionView::TaskDlgSectionView(TechDraw::DrawViewSection* section) : TaskDialog()
{
    widget = new TaskSectionView(section);
    taskbox =
        new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("actions/TechDraw_SectionView"),
                                   widget->windowTitle(), true, nullptr);

    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}
TaskDlgSectionView::~TaskDlgSectionView() {}

void TaskDlgSectionView::update()
{
    //widget->updateTask();
}

//==== calls from the TaskView ===============================================================
void TaskDlgSectionView::open() {}

bool TaskDlgSectionView::accept()
{
    widget->accept();
    return true;
}

bool TaskDlgSectionView::reject()
{
    widget->reject();
    return true;
}

bool TaskDlgSectionView::holdsTransaction() const
{
    return widget->holdsTransaction();
}

#include <Mod/TechDraw/Gui/moc_TaskSectionView.cpp>
