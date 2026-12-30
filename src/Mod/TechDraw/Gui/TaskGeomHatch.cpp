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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <cmath>
# include <QBoxLayout>
# include <QGroupBox>
# include <QTimer>
#endif // #ifndef _PreComp_

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Vector3D.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/ViewProvider.h>
#include <Mod/TechDraw/App/DrawGeomHatch.h>
#include <Mod/TechDraw/App/DrawView.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include "DrawGuiUtil.h"
#include "TaskGeomHatch.h"
#include "TaskReferenceList.h"
#include "ui_TaskGeomHatch.h"
#include "ViewProviderGeomHatch.h"


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

TaskGeomHatch::TaskGeomHatch(TechDraw::DrawGeomHatch* inHatch, TechDrawGui::ViewProviderGeomHatch* inVp, bool mode) :
    ui(new Ui_TaskGeomHatch),
    m_hatch(inHatch),
    m_createMode(mode)
{
    ui->setupUi(this);
    connect(ui->fcFile, &FileChooser::fileNameSelected, this, &TaskGeomHatch::onFileChanged);

    m_source = dynamic_cast<TechDraw::DrawView*>(m_hatch->Source.getValue());
    getParameters();
    initUi();
    if (!m_createMode) {
        // Each change a step of its own, or the edit one held to OK, as the
        // other TechDraw edits take them; Cancel takes them back (register 396)
        m_steps = new Gui::EditSteps(inVp, this);
        if (!m_steps->isOn()) {
            hatchView()->getDocument()->openCommand(
                QT_TRANSLATE_NOOP("Command", "Edit geometric hatch"));
        }
        addReferences();
        // once the edit is up, so the change is the edit's: its step, or in
        // the transaction it holds
        QTimer::singleShot(0, this, [this]() { takeByName(); });
    }
}

std::vector<App::DocumentObjectT> TaskGeomHatch::standsOn() const
{
    return {m_source.name(), m_hatch.name()};
}

TechDrawGui::ViewProviderGeomHatch* TaskGeomHatch::hatchView() const
{
    auto vp = dynamic_cast<TechDrawGui::ViewProviderGeomHatch*>(
        Gui::Application::Instance->getViewProvider(m_hatch));
    if (!vp) {
        THROWM(Base::RuntimeError, "The hatch is deleted: " + m_hatch.name().getObjectName())
    }
    return vp;
}

void TaskGeomHatch::addReferences()
{
    // copies, by name as the panel's
    App::HeldObject<TechDraw::DrawViewPart> dvp(dynamic_cast<TechDraw::DrawViewPart*>(m_source.get()));
    if (!dvp) {
        return;
    }
    auto box = new QGroupBox(tr("Faces"), this);
    auto boxLayout = new QVBoxLayout(box);
    App::HeldObject<TechDraw::DrawGeomHatch> hatch = m_hatch;
    m_refs = new TaskReferenceList(
        dvp, QStringList {QStringLiteral("Face")},
        [hatch]() { return hatch->Source.getSubValues(); },
        [this, hatch, dvp](int index, const std::string& subName) {
            std::vector<std::string> subs = hatch->Source.getSubValues();
            if (index < 0 || index >= int(subs.size())) {
                return false;
            }
            if (m_steps && m_steps->isOn()) {
                m_steps->step();
            }
            subs.at(index) = subName;
            hatch->Source.setValue(dvp, subs);
            Gui::Command::updateActive();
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

void TaskGeomHatch::takeByName()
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

void TaskGeomHatch::showGuesses()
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
        if (m_source) {
            m_source->requestPaint();
        }
    }
}

void TaskGeomHatch::acceptGuesses()
{
    if (!m_refs || m_refs->guesses().empty()) {
        return;
    }
    // written through the replacer: the edit's step, or in its transaction
    m_refs->acceptGuesses();
    if (m_steps && m_steps->isOn()) {
        App::Document* doc = m_hatch->getDocument();
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid, doc);
        if (tid) {
            doc->renameTransaction(QT_TRANSLATE_NOOP("Command", "Accept guessed reference"), tid);
        }
    }
}

void TaskGeomHatch::dropGuesses()
{
    if (m_hatch && !m_hatch->editGuess().empty()) {
        m_hatch->setEditGuess({});
    }
}

void TaskGeomHatch::initUi()
{
    ui->fcFile->setFileName(QString::fromUtf8(m_file.data(), m_file.size()));
    std::vector<std::string> names = PATLineSpec::getPatternList(m_file);
    QStringList qsNames = listToQ(names);

    ui->cbName->addItems(qsNames);
    int nameIndex = ui->cbName->findText(QString::fromUtf8(m_name.data(), m_name.size()));
    if (nameIndex > -1) {
        ui->cbName->setCurrentIndex(nameIndex);
    } else {
        Base::Console().Warning("Warning - Pattern name *%s* not found in current PAT File\n", m_name.c_str());
    }
    connect(ui->cbName, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskGeomHatch::onNameChanged);

    ui->sbScale->setValue(m_scale);
    ui->sbScale->setSingleStep(0.1);
    connect(ui->sbScale, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskGeomHatch::onScaleChanged);
    ui->sbWeight->setValue(m_weight);
    ui->sbWeight->setSingleStep(0.1);
    connect(ui->sbWeight, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskGeomHatch::onLineWeightChanged);
    ui->ccColor->setColor(m_color.asValue<QColor>());
    connect(ui->ccColor, &ColorButton::changed, this, &TaskGeomHatch::onColorChanged);

    ui->dsbRotation->setValue(m_rotation);
    connect(ui->dsbRotation, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskGeomHatch::onRotationChanged);
    ui->dsbOffsetX->setValue(m_offset.x);
    connect(ui->dsbOffsetX, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskGeomHatch::onOffsetChanged);
    ui->dsbOffsetY->setValue(m_offset.y);
    connect(ui->dsbOffsetY, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskGeomHatch::onOffsetChanged);
}

void TaskGeomHatch::onFileChanged()
{
    m_file = ui->fcFile->fileName().toUtf8().constData();
    std::vector<std::string> names = PATLineSpec::getPatternList(m_file);
    QStringList qsNames = listToQ(names);
    ui->cbName->clear();
    ui->cbName->addItems(qsNames);
    m_hatch->FilePattern.setValue(m_file);
    onNameChanged();                      //pattern name from old file is not
                                          //necessarily present in new file!
}

void TaskGeomHatch::onNameChanged()
{
    QString cText = ui->cbName->currentText();
    m_name = cText.toUtf8().constData();
    m_hatch->NamePattern.setValue(m_name);
}

void TaskGeomHatch::onScaleChanged()
{
    m_scale = ui->sbScale->value().getValue();
    m_hatch->ScalePattern.setValue(ui->sbScale->value().getValue());
    m_source->requestPaint();
}

void TaskGeomHatch::onRotationChanged()
{
    m_rotation = ui->dsbRotation->value();
    m_hatch->PatternRotation.setValue(m_rotation);
    m_source->requestPaint();
}

void TaskGeomHatch::onOffsetChanged()
{
    Base::Vector3d offset(ui->dsbOffsetX->value(), ui->dsbOffsetY->value(), 0.0);
    m_offset = offset;
    m_hatch->PatternOffset.setValue(m_offset);
    m_source->requestPaint();
}

void TaskGeomHatch::onLineWeightChanged()
{
    m_weight =ui->sbWeight->value().getValue();
    hatchView()->WeightPattern.setValue(ui->sbWeight->value().getValue());
    m_source->requestPaint();
}

void TaskGeomHatch::onColorChanged()
{
    m_color.setValue<QColor>(ui->ccColor->color());
    hatchView()->ColorPattern.setValue(m_color);
}

bool TaskGeomHatch::accept()
{
    if (!m_steps) {
        // a creation: the values in its transaction, the one step committed
        updateValues();
        Gui::Command::updateActive();
        Gui::Command::commitCommand();
        Gui::cmdGuiDocument(m_hatch.get(), "resetEdit()");
        if (m_source) {
            m_source->requestPaint();
        }
        return true;
    }
    // an edit: its changes are made as they come -- nothing set again here,
    // which would be a step of its own; a guess left is accepted
    acceptGuesses();
    dropGuesses();
    if (m_steps->isOn()) {
        m_steps->close();
        Gui::Command::updateActive();
        m_steps->endEdit();
    }
    else {
        Gui::Document* doc = hatchView()->getDocument();
        Gui::Command::updateActive();
        Gui::Command::commitCommand();
        doc->resetEdit();
    }
    if (m_source) {
        m_source->requestPaint();
    }
    return true;
}

bool TaskGeomHatch::reject()
{
    if (!m_steps) {
        // a creation: aborted, the hatch it made gone with it
        App::Document* doc = m_source.name().getDocument();
        Gui::Command::abortCommand();
        DrawGuiUtil::removeMade(m_hatch, QT_TRANSLATE_NOOP("Command", "Create GeomHatch"));
        Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
        if (doc) {
            doc->recompute();
        }
        return false;
    }
    // an edit: a guess dropped (it changed nothing), its own steps taken back,
    // or the transaction it holds aborted -- and the view drawn again as it is
    dropGuesses();
    if (!m_steps->reject()) {
        // By name: the hatch may be what was deleted (register 1473)
        if (Gui::Document* doc = Gui::Application::Instance->getDocument(
                m_hatch.name().getDocumentName().c_str())) {
            doc->abortCommand();
            doc->resetEdit();
        }
    }
    Gui::Command::updateActive();
    if (m_source) {
        m_source->requestPaint();
    }
    return false;
}

void TaskGeomHatch::getParameters()
{
    m_file   = m_hatch->FilePattern.getValue();
    m_name   = m_hatch->NamePattern.getValue();
    m_scale  = m_hatch->ScalePattern.getValue();
    m_rotation = m_hatch->PatternRotation.getValue();
    m_offset   = m_hatch->PatternOffset.getValue();
    m_color  = hatchView()->ColorPattern.getValue();
    m_weight = hatchView()->WeightPattern.getValue();
    if (!getCreateMode()) {
        m_origFile   = m_hatch->FilePattern.getValue();
        m_origName   = m_hatch->NamePattern.getValue();
        m_origScale  = m_hatch->ScalePattern.getValue();
        m_origColor  = hatchView()->ColorPattern.getValue();
        m_origWeight = hatchView()->WeightPattern.getValue();
        m_origRotation = m_hatch->PatternRotation.getValue();
        m_origOffset   = m_hatch->PatternOffset.getValue();
    }
}

//move values from screen to DocObjs
void TaskGeomHatch::updateValues()
{
//    Base::Console().Message("TGH::updateValues()\n");
    m_file = (ui->fcFile->fileName()).toUtf8().constData();
    m_hatch->FilePattern.setValue(m_file);
    QString cText = ui->cbName->currentText();
    m_name = cText.toUtf8().constData();
    m_hatch->NamePattern.setValue(m_name);
    m_scale = ui->sbScale->value().getValue();
    m_hatch->ScalePattern.setValue(m_scale);
    m_color.setValue<QColor>(ui->ccColor->color());
    hatchView()->ColorPattern.setValue(m_color);
    m_weight = ui->sbWeight->value().getValue();
    hatchView()->WeightPattern.setValue(m_weight);
    m_hatch->PatternRotation.setValue(ui->dsbRotation->value());
}

QStringList TaskGeomHatch::listToQ(std::vector<std::string> inList)
{
    QStringList result;
    for (auto& s: inList) {
        QString qs = QString::fromUtf8(s.data(), s.size());
        result.append(qs);
    }
    return result;
}

void TaskGeomHatch::changeEvent(QEvent *event)
{
    if (event->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
    }
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgGeomHatch::TaskDlgGeomHatch(TechDraw::DrawGeomHatch* inHatch, TechDrawGui::ViewProviderGeomHatch* inVp, bool mode) :
    TaskDialog()
{
    widget  = new TaskGeomHatch(inHatch, inVp, mode);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("TechDraw_TreeView"),
                                         widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    closeWith([this]() { return widget->standsOn(); });
    // A new hatch is made as the panel opens, outside an edit: an Undo with
    // the panel open takes it away, and nothing else closes the panel left
    // on it (port of upstream 024f80c8de, register 586)
    setAutoCloseOnTransactionChange(mode);
}

TaskDlgGeomHatch::~TaskDlgGeomHatch()
{
}

void TaskDlgGeomHatch::setCreateMode(bool mode)
{
    widget->setCreateMode(mode);
}

void TaskDlgGeomHatch::update()
{
    //widget->updateTask();
}

//==== calls from the TaskView ===============================================================
void TaskDlgGeomHatch::open()
{
    // the panel holds the transaction: an edit's steps, or the creation's
    // (register 396)
}

void TaskDlgGeomHatch::clicked(int i)
{
    Q_UNUSED(i);
}

bool TaskDlgGeomHatch::accept()
{
    widget->accept();
    return true;
}

bool TaskDlgGeomHatch::reject()
{
    widget->reject();
    return true;
}

#include <Mod/TechDraw/Gui/moc_TaskGeomHatch.cpp>
