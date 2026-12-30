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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <cmath>
# include <QBoxLayout>
# include <QGroupBox>
# include <QTimer>
#endif // #ifndef _PreComp_

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/Tools.h>
#include <Base/Vector3D.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/ViewProvider.h>
#include <Mod/TechDraw/App/DrawHatch.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include "DrawGuiUtil.h"
#include "TaskHatch.h"
#include "TaskReferenceList.h"
#include "ui_TaskHatch.h"
#include "ViewProviderHatch.h"


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

//ctor for creation
TaskHatch::TaskHatch(TechDraw::DrawViewPart* inDvp, std::vector<std::string> subs) :
    ui(new Ui_TaskHatch),
    m_dvp(inDvp),
    m_subs(subs)
{
    ui->setupUi(this);

    // the boxes filled before they are listened to: filling them is no change
    setUiPrimary();
    connectChanges();
    // A creation is one step whatever the setting: the hatch made in it, every
    // change in it; OK commits it, Cancel aborts it and nothing is left
    // (register 396)
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Create Hatch"));
}

//ctor for edit
TaskHatch::TaskHatch(TechDrawGui::ViewProviderHatch* inVp) :
    ui(new Ui_TaskHatch),
    m_hatch(inVp->getViewObject())
{
//    Base::Console().Message("TH::TH() - edit\n");
    ui->setupUi(this);
    App::DocumentObject* obj = m_hatch->Source.getValue();
    m_dvp = static_cast<TechDraw::DrawViewPart*>(obj);


    saveHatchState();
    // the boxes filled before they are listened to: filling them changed the
    // hatch, a step of the document's edit command before the panel's own
    // (register 396)
    setUiEdit();
    connectChanges();
    // Each change a step of its own, or the edit one held to OK, as the
    // other TechDraw edits take them; Cancel takes them back (register 396)
    m_steps = new Gui::EditSteps(inVp, this);
    if (!m_steps->isOn()) {
        hatchView()->getDocument()->openCommand(QT_TRANSLATE_NOOP("Command", "Edit hatch"));
    }
    addReferences();
    QTimer::singleShot(0, this, [this]() { takeByName(); });
}

std::vector<App::DocumentObjectT> TaskHatch::standsOn() const
{
    return {m_dvp.name(), m_hatch.name()};
}

TechDrawGui::ViewProviderHatch* TaskHatch::hatchView() const
{
    auto vp = dynamic_cast<TechDrawGui::ViewProviderHatch*>(
        Gui::Application::Instance->getViewProvider(m_hatch));
    if (!vp) {
        THROWM(Base::RuntimeError, "The hatch is deleted: " + m_hatch.name().getObjectName())
    }
    return vp;
}

void TaskHatch::connectChanges()
{
    connect(ui->fcFile, &FileChooser::fileNameSelected, this, &TaskHatch::onFileChanged);
    connect(ui->sbScale, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskHatch::onScaleChanged);
    connect(ui->ccColor, &ColorButton::changed, this, &TaskHatch::onColorChanged);
    connect(ui->dsbRotation, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskHatch::onRotationChanged);
    connect(ui->dsbOffsetX, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskHatch::onOffsetChanged);
    connect(ui->dsbOffsetY, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskHatch::onOffsetChanged);
}

void TaskHatch::addReferences()
{
    auto box = new QGroupBox(tr("Faces"), this);
    auto boxLayout = new QVBoxLayout(box);
    // copies, by name as the panel's
    App::HeldObject<TechDraw::DrawHatch> hatch = m_hatch;
    App::HeldObject<TechDraw::DrawViewPart> dvp = m_dvp;
    m_refs = new TaskReferenceList(
        dvp, QStringList {QStringLiteral("Face")},
        [hatch]() { return hatch->Source.getSubValues(); },
        [this, hatch, dvp](int index, const std::string& subName) {
            std::vector<std::string> subs = hatch->Source.getSubValues();
            if (index < 0 || index >= int(subs.size())) {
                return false;
            }
            // the edit's: its step, or in the transaction it holds
            if (m_steps && m_steps->isOn()) {
                m_steps->step();
            }
            subs.at(index) = subName;
            hatch->Source.setValue(dvp, subs);
            Command::updateActive();
            return true;
        },
        [hatch]() {
            const char* status = hatch->isError() ? hatch->getStatusString() : nullptr;
            return std::string(status ? status : "");
        },
        box);
    m_refs->setMissing([hatch]() { return hatch->findMissing(); });
    boxLayout->addWidget(m_refs);
    if (auto vbox = qobject_cast<QBoxLayout*>(layout())) {
        vbox->insertWidget(0, box);
    }
}

void TaskHatch::takeByName()
{
    // guessed, not taken: nothing changes until OK writes it (register 449)
    if (!m_hatch || !m_refs) {
        return;
    }
    std::vector<TechDraw::ReferenceNameMatch> guesses = m_hatch->findByName();
    if (guesses.empty()) {
        return;
    }
    for (auto& guess : guesses) {
        Base::Console().Warning("%s: face %s guessed to be %s by its name for this edit; check "
                                "it: OK accepts it, Cancel leaves the face as it was\n",
                                m_hatch->Label.getValue(), guess.was.c_str(), guess.now.c_str());
    }
    m_refs->setGuessesChanged([this]() { showGuesses(); });
    m_refs->setGuesses(guesses, true);
    showGuesses();
}

void TaskHatch::showGuesses()
{
    if (!m_hatch) {
        return;
    }
    std::map<int, std::string> guess;
    if (m_refs) {
        for (auto& g : m_refs->guesses()) {
            guess[g.index] = g.now;
        }
    }
    if (guess != m_hatch->editGuess()) {
        m_hatch->setEditGuess(guess);
        if (m_dvp) {
            m_dvp->requestPaint();
        }
    }
}

void TaskHatch::acceptGuesses()
{
    if (!m_refs || m_refs->guesses().empty()) {
        return;
    }
    // written through the replacer: the edit's step, or in its transaction
    m_refs->acceptGuesses();
    if (m_steps && m_steps->isOn()) {
        // the step named for what the user did, not "Edit <Label>"
        App::Document* doc = m_hatch->getDocument();
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid, doc);
        if (tid) {
            doc->renameTransaction(QT_TRANSLATE_NOOP("Command", "Accept guessed reference"), tid);
        }
    }
}

void TaskHatch::dropGuesses()
{
    if (m_hatch && !m_hatch->editGuess().empty()) {
        m_hatch->setEditGuess({});
    }
}
TaskHatch::~TaskHatch()
{
}

void TaskHatch::setUiPrimary()
{
    setWindowTitle(QObject::tr("Create Face Hatch"));
    ui->fcFile->setFileName(Base::Tools::fromStdString(DrawHatch::prefSvgHatch()));
    ui->fcFile->setFilter(QString::fromUtf8(
            "SVG files (*.svg *.SVG);;Bitmap files(*.jpg *.jpeg *.png *.bmp);;All files (*)"));
    ui->sbScale->setValue(1.0);
    ui->sbScale->setSingleStep(0.1);
    ui->ccColor->setColor(TechDraw::DrawHatch::prefSvgHatchColor().asValue<QColor>());
    ui->dsbRotation->setValue(0.0);
}

void TaskHatch::setUiEdit()
{
    setWindowTitle(QObject::tr("Edit Face Hatch"));
    ui->fcFile->setFileName(Base::Tools::fromStdString(m_saveFile));
    ui->fcFile->setFilter(QString::fromUtf8(
            "SVG files (*.svg *.SVG);;Bitmap files(*.jpg *.jpeg *.png *.bmp);;All files (*)"));
    ui->sbScale->setValue(m_saveScale);
    ui->sbScale->setSingleStep(0.1);
    ui->ccColor->setColor(m_saveColor.asValue<QColor>());
    ui->dsbRotation->setValue(m_saveRotation);
    ui->dsbOffsetX->setValue(m_saveOffset.x);
    ui->dsbOffsetY->setValue(m_saveOffset.y);
}

void TaskHatch::saveHatchState()
{
    m_saveFile = m_hatch->HatchPattern.getValue();
    m_saveScale = hatchView()->HatchScale.getValue();
    m_saveColor = hatchView()->HatchColor.getValue();
    m_saveRotation = hatchView()->HatchRotation.getValue();
    m_saveOffset = hatchView()->HatchOffset.getValue();
}

void TaskHatch::onFileChanged()
{
    m_file = Base::Tools::toStdString(ui->fcFile->fileName());
    apply();
}

void TaskHatch::onScaleChanged()
{
    m_scale = ui->sbScale->value().getValue();
    apply();
}

void TaskHatch::onColorChanged()
{
    m_color.setValue<QColor>(ui->ccColor->color());
    apply();
}

void TaskHatch::onRotationChanged()
{
    m_rotation = ui->dsbRotation->value();
    apply();
}

void TaskHatch::onOffsetChanged()
{
    m_offset.x = ui->dsbOffsetX->value();
    m_offset.y = ui->dsbOffsetY->value();
    apply();
}

void TaskHatch::apply(bool forceUpdate)
{
    Q_UNUSED(forceUpdate)
//    Base::Console().Message("TH::apply() - m_hatch: %X\n", m_hatch);
    if (!m_hatch) {
        createHatch();
    }
    if (m_hatch) {
        updateHatch();
    }

    if (m_dvp) {
        //only need requestPaint to hatch the face
//        m_dvp->requestPaint();
        //need a recompute in order to claimChildren in tree
        Gui::Command::updateActive();
    }
}

void TaskHatch::createHatch()
{
//    Base::Console().Message("TH::createHatch()\n");
    App::Document* doc = m_dvp->getDocument();

    // TODO: the structured label for Hatch (and GeomHatch) should be retired.
    const std::string objectName("Hatch");
    std::string FeatName = doc->getUniqueObjectName(objectName.c_str());
//    std::string generatedSuffix {FeatName.substr(objectName.length())};
//    std::string translatedObjectName{tr(objectName.c_str()).toStdString()};
//    std::stringstream featLabel;
//    featLabel << translatedObjectName << generatedSuffix << "F" <<
//                    TechDraw::DrawUtil::getIndexFromName(m_subs.at(0)); //use 1st face# for label

    // in the creation's transaction (the constructor's)
    Command::doCommand(Command::Doc, "App.activeDocument().addObject('TechDraw::DrawHatch', '%s')", FeatName.c_str());
//    Command::doCommand(Command::Doc, "App.activeDocument().%s.Label = '%s'", FeatName.c_str(), featLabel.str().c_str());
    Command::doCommand(Command::Doc, "App.activeDocument().%s.translateLabel('DrawHatch', 'Hatch', '%s')",
              FeatName.c_str(), FeatName.c_str());

    m_hatch = static_cast<TechDraw::DrawHatch *>(doc->getObject(FeatName.c_str()));
    m_hatch->Source.setValue(m_dvp, m_subs);

    Command::doCommand(Command::Doc, "App.activeDocument().%s.HatchPattern = %s",
                       FeatName.c_str(),
                       Base::Tools::pythonLiteral(ui->fcFile->fileName()).c_str());

    //view provider properties
    if (auto vp = dynamic_cast<TechDrawGui::ViewProviderHatch*>(
            Gui::Application::Instance->getViewProvider(m_hatch))) {
        App::Color ac;
        ac.setValue<QColor>(ui->ccColor->color());
        vp->HatchColor.setValue(ac);
        vp->HatchScale.setValue(ui->sbScale->value().getValue());
        vp->HatchRotation.setValue(ui->dsbRotation->value());
        Base::Vector3d offset(ui->dsbOffsetX->value(), ui->dsbOffsetY->value(), 0.0);
        vp->HatchOffset.setValue(offset);
    } else {
        Base::Console().Error("TaskHatch - Hatch has no ViewProvider\n");
    }
    Command::updateActive();
}

void TaskHatch::updateHatch()
{
//    Base::Console().Message("TH::updateHatch()\n");
    std::string FeatName = m_hatch->getNameInDocument();

    // a creation's in its transaction; an edit's its step, or in the
    // transaction it holds (register 396: each change its own command made
    // a step per change whatever the setting, and Cancel kept them)
    Command::doCommand(Command::Doc, "App.activeDocument().%s.HatchPattern = %s",
                       FeatName.c_str(),
                       Base::Tools::pythonLiteral(ui->fcFile->fileName()).c_str());

    App::Color ac;
    ac.setValue<QColor>(ui->ccColor->color());
    hatchView()->HatchColor.setValue(ac);
    hatchView()->HatchScale.setValue(ui->sbScale->value().getValue());
    hatchView()->HatchRotation.setValue(ui->dsbRotation->value());
    Base::Vector3d offset(ui->dsbOffsetX->value(), ui->dsbOffsetY->value(), 0.0);
    hatchView()->HatchOffset.setValue(offset);
    Command::updateActive();
}

bool TaskHatch::accept()
{
    if (!m_steps) {
        // a creation: made now if no change made it, and the one step committed
        apply(true);
        Gui::Command::commitCommand();
        Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
        return true;
    }
    // an edit: its changes are made as they come -- nothing applied again
    // here, which would be a step of its own; a guess left is accepted
    acceptGuesses();
    dropGuesses();
    if (m_steps->isOn()) {
        m_steps->close();
        Command::updateActive();
        m_steps->endEdit();
        if (m_dvp) {
            m_dvp->requestPaint();
        }
        return true;
    }
    Gui::Document* doc = hatchView()->getDocument();
    Command::updateActive();
    Command::commitCommand();
    doc->resetEdit();
    if (m_dvp) {
        m_dvp->requestPaint();
    }
    return true;
}

bool TaskHatch::reject()
{
    if (!m_steps) {
        // a creation: aborted, the hatch it made gone with it
        Gui::Command::abortCommand();
        DrawGuiUtil::removeMade(m_hatch, QT_TRANSLATE_NOOP("Command", "Create Hatch"));
        if (m_dvp) {
            m_dvp->getDocument()->recompute();
        }
        Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
        return false;
    }
    // an edit: a guess dropped (it changed nothing), its own steps taken back,
    // or the transaction it holds aborted -- and the view drawn again as it is:
    // undone, the hatch is not repainted by itself
    dropGuesses();
    if (!m_steps->reject()) {
        // By name: the hatch may be what was deleted (register 1473)
        if (Gui::Document* doc = Gui::Application::Instance->getDocument(
                m_hatch.name().getDocumentName().c_str())) {
            doc->abortCommand();
            doc->resetEdit();
        }
    }
    Command::updateActive();
    if (m_dvp) {
        m_dvp->requestPaint();
    }
    return false;
}

void TaskHatch::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgHatch::TaskDlgHatch(TechDraw::DrawViewPart* inDvp, std::vector<std::string> subs) :
    TaskDialog()
{
    widget  = new TaskHatch(inDvp, subs);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("TechDraw_TreeHatch"),
                                         widget->windowTitle(), true, 0);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}

TaskDlgHatch::TaskDlgHatch(TechDrawGui::ViewProviderHatch* inVp) :
    TaskDialog()
{
    widget  = new TaskHatch(inVp);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("TechDraw_TreeHatch"),
                                         widget->windowTitle(), true, 0);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
}

TaskDlgHatch::~TaskDlgHatch()
{
}

void TaskDlgHatch::update()
{
    //widget->updateTask();
}

//==== calls from the TaskView ===============================================================
void TaskDlgHatch::open()
{
}

void TaskDlgHatch::clicked(int i)
{
    Q_UNUSED(i);
}

bool TaskDlgHatch::accept()
{
    widget->accept();
    return true;
}

bool TaskDlgHatch::reject()
{
    widget->reject();
    return true;
}

#include <Mod/TechDraw/Gui/moc_TaskHatch.cpp>
