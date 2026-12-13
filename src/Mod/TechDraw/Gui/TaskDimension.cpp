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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <QCoreApplication>
# include <QListWidget>
# include <QMessageBox>
# include <QTimer>
#endif // #ifndef _PreComp_

#include <App/Application.h>
#include <Base/Console.h>

#include <App/Document.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection.h>
#include <Gui/SelectionObject.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include "ui_TaskDimension.h"
#include "TaskDimension.h"
#include "TaskReferenceList.h"
#include "QGIViewDimension.h"
#include "ViewProviderDimension.h"


using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

namespace
{
QString said(const char* text)
{
    return QCoreApplication::translate("TechDrawGui::TaskDimension", text);
}

//! the panel's words for one guess, the guessed row's tool tip (approved by
//! the user, 2026-12-13)
QString guessSaid(const TechDraw::DrawViewDimension::EditGuess& guess)
{
    return (guess.byName ? said("Guessed when this edit opened: %1, the element that has the old "
                                "name now. It is drawn in red until you accept it. Check "
                                "carefully that it is the element to measure: OK accepts it, "
                                "Reattach picks another, Cancel leaves the dimension as it was.")
                         : said("Guessed when this edit opened: %1, the element that has the old "
                                "number now. It is drawn in red until you accept it. Check "
                                "carefully that it is the element to measure: OK accepts it, "
                                "Reattach picks another, Cancel leaves the dimension as it was."))
        .arg(QString::fromStdString(guess.element));
}

//! the panel's words for the guesses of an edit, one or several
QString guessesSaid(const std::map<int, TechDraw::DrawViewDimension::EditGuess>& guesses)
{
    if (guesses.size() == 1) {
        return guessSaid(guesses.begin()->second);
    }
    QStringList each;
    for (const auto& entry : guesses) {
        each << (entry.second.byName ? said("%1, the element that has the old name now")
                                     : said("%1, the element that has the old number now"))
                    .arg(QString::fromStdString(entry.second.element));
    }
    return said("Guessed when this edit opened: %1. They are drawn in red until you accept them. "
                "Check carefully that they are the elements to measure: OK accepts them, Reattach "
                "picks another, Cancel leaves the dimension as it was.")
        .arg(each.join(QStringLiteral("; ")));
}
}  // namespace

TaskDimension::TaskDimension(QGIViewDimension *parent, ViewProviderDimension *dimensionVP) :
    ui(new Ui_TaskDimension)
{
    m_parent = parent;
    m_dimensionVP = dimensionVP;
    // Each change a step of its own with PerViewEdit on, so the edit may
    // run beside another view's (docs/HandsOnQueue.md entry 232)
    m_steps = new Gui::EditSteps(dimensionVP, this);

    ui->setupUi(this);

    // Tolerancing
    ui->cbTheoreticallyExact->setChecked(parent->getDimFeat()->TheoreticalExact.getValue());
    connect(ui->cbTheoreticallyExact, &QCheckBox::stateChanged, this, &TaskDimension::onTheoreticallyExactChanged);
    // if TheoreticalExact disable tolerances
    if (parent->getDimFeat()->TheoreticalExact.getValue()) {
        ui->cbEqualTolerance->setDisabled(true);
        ui->qsbOvertolerance->setDisabled(true);
        ui->qsbUndertolerance->setDisabled(true);
        ui->leFormatSpecifierOverTolerance->setDisabled(true);
        ui->leFormatSpecifierUnderTolerance->setDisabled(true);
    }
    ui->cbEqualTolerance->setChecked(parent->getDimFeat()->EqualTolerance.getValue());
    connect(ui->cbEqualTolerance, &QCheckBox::stateChanged, this, &TaskDimension::onEqualToleranceChanged);
    // if EqualTolerance overtolernace must not be negative
    if (parent->getDimFeat()->EqualTolerance.getValue())
        ui->qsbOvertolerance->setMinimum(0.0);
    if ((parent->getDimFeat()->Type.isValue("Angle")) ||
        (parent->getDimFeat()->Type.isValue("Angle3Pt"))) {
        ui->qsbOvertolerance->setUnit(Base::Unit::Angle);
        ui->qsbUndertolerance->setUnit(Base::Unit::Angle);
    }
    else {
        ui->qsbOvertolerance->setUnit(Base::Unit::Length);
        ui->qsbUndertolerance->setUnit(Base::Unit::Length);
    }
    ui->qsbOvertolerance->setValue(parent->getDimFeat()->OverTolerance.getValue());
    ui->qsbUndertolerance->setValue(parent->getDimFeat()->UnderTolerance.getValue());
    connect(ui->qsbOvertolerance, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskDimension::onOvertoleranceChanged);
    connect(ui->qsbUndertolerance, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskDimension::onUndertoleranceChanged);
    // undertolerance is disabled when EqualTolerance is true
    if (ui->cbEqualTolerance->isChecked()) {
        ui->qsbUndertolerance->setDisabled(true);
        ui->leFormatSpecifierUnderTolerance->setDisabled(true);
    }

    // Formatting
    std::string StringValue = parent->getDimFeat()->FormatSpec.getValue();
    QString qs = QString::fromUtf8(StringValue.data(), StringValue.size());
    ui->leFormatSpecifier->setText(qs);
    connect(ui->leFormatSpecifier, &QLineEdit::textChanged, this, &TaskDimension::onFormatSpecifierChanged);
    ui->cbArbitrary->setChecked(parent->getDimFeat()->Arbitrary.getValue());
    connect(ui->cbArbitrary, &QCheckBox::stateChanged, this, &TaskDimension::onArbitraryChanged);
    StringValue = parent->getDimFeat()->FormatSpecOverTolerance.getValue();
    qs = QString::fromUtf8(StringValue.data(), StringValue.size());
    ui->leFormatSpecifierOverTolerance->setText(qs);
    StringValue = parent->getDimFeat()->FormatSpecUnderTolerance.getValue();
    qs = QString::fromUtf8(StringValue.data(), StringValue.size());
    ui->leFormatSpecifierUnderTolerance->setText(qs);
    connect(ui->leFormatSpecifierOverTolerance, &QLineEdit::textChanged, this, &TaskDimension::onFormatSpecifierOverToleranceChanged);
    connect(ui->leFormatSpecifierUnderTolerance, &QLineEdit::textChanged, this, &TaskDimension::onFormatSpecifierUnderToleranceChanged);
    ui->cbArbitraryTolerances->setChecked(parent->getDimFeat()->ArbitraryTolerances.getValue());
    connect(ui->cbArbitraryTolerances, &QCheckBox::stateChanged, this, &TaskDimension::onArbitraryTolerancesChanged);

    // Display Style
    if (dimensionVP) {
        ui->cbArrowheads->setChecked(dimensionVP->FlipArrowheads.getValue());
        connect(ui->cbArrowheads, &QCheckBox::stateChanged, this, &TaskDimension::onFlipArrowheadsChanged);
        ui->dimensionColor->setColor(dimensionVP->Color.getValue().asValue<QColor>());
        connect(ui->dimensionColor, &ColorButton::changed, this, &TaskDimension::onColorChanged);
        ui->qsbFontSize->setValue(dimensionVP->Fontsize.getValue());
        ui->qsbFontSize->setUnit(Base::Unit::Length);
        ui->qsbFontSize->setMinimum(0);
        connect(ui->qsbFontSize, qOverload<double>(&QuantitySpinBox::valueChanged), this, &TaskDimension::onFontsizeChanged);
        ui->comboDrawingStyle->setCurrentIndex(dimensionVP->StandardAndStyle.getValue());
        connect(ui->comboDrawingStyle, qOverload<int>(&QComboBox::currentIndexChanged), this, &TaskDimension::onDrawingStyleChanged);
    }

    // Lines
    ui->rbOverride->setChecked(parent->getDimFeat()->AngleOverride.getValue());
    connect(ui->rbOverride, &QRadioButton::toggled, this, &TaskDimension::onOverrideToggled);
    ui->dsbDimAngle->setValue(parent->getDimFeat()->LineAngle.getValue());
    connect(ui->dsbDimAngle, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskDimension::onDimAngleChanged);
    ui->dsbExtAngle->setValue(parent->getDimFeat()->ExtensionAngle.getValue());
    connect(ui->dsbExtAngle, qOverload<double>(&QDoubleSpinBox::valueChanged), this, &TaskDimension::onExtAngleChanged);
    connect(ui->pbDimUseDefault, &QPushButton::clicked, this, &TaskDimension::onDimUseDefaultClicked);
    connect(ui->pbDimUseSelection, &QPushButton::clicked, this, &TaskDimension::onDimUseSelectionClicked);
    connect(ui->pbExtUseDefault, &QPushButton::clicked, this, &TaskDimension::onExtUseDefaultClicked);
    connect(ui->pbExtUseSelection, &QPushButton::clicked, this, &TaskDimension::onExtUseSelectionClicked);

    // References
    connect(ui->pbReattach, &QPushButton::toggled, this, &TaskDimension::onReattachToggled);
    fillReferences();
    showMessage();

    if (!m_steps->isOn()) {
        Gui::Document* doc = m_dimensionVP->getDocument();
        // the step the undo list shows for the whole edit
        doc->openCommand(QT_TRANSLATE_NOOP("Command", "Edit dimension"));
    }
    // once the edit is up, so the change is the edit's: its step, or in the
    // transaction it holds
    QTimer::singleShot(0, this, [this]() { takeGuesses(); });
}

TechDraw::DrawViewDimension* TaskDimension::getDim() const
{
    return m_dimensionVP
        ? dynamic_cast<TechDraw::DrawViewDimension*>(m_dimensionVP->getObject())
        : nullptr;
}

void TaskDimension::takeGuesses()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    m_guesses = dim->guessesForEdit();
    if (m_guesses.empty()) {
        return;
    }
    for (auto& guess : m_guesses) {
        Base::Console().Warning("%s: %s guessed for this edit (it has the old %s now). Check it: "
                                "OK accepts it, Cancel leaves the dimension as it was.\n",
                                dim->Label.getValue(), guess.second.element.c_str(),
                                guess.second.byName ? "name" : "number");
    }
    showGuesses();
}

void TaskDimension::showGuesses()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    std::map<int, std::string> guess;
    for (auto& entry : m_guesses) {
        guess[entry.first] = entry.second.element;
    }
    if (guess != dim->editGuess()) {
        dim->setEditGuess(guess);
        if (m_parent) {
            m_parent->updateView(true);
        }
    }
    fillReferences();
    showMessage();
}

void TaskDimension::dropGuesses()
{
    m_guesses.clear();
    auto dim = getDim();
    if (dim && !dim->editGuess().empty()) {
        dim->setEditGuess({});
        if (m_parent) {
            m_parent->updateView(true);
        }
    }
}

void TaskDimension::acceptGuesses()
{
    auto dim = getDim();
    if (!dim || m_guesses.empty()) {
        dropGuesses();
        return;
    }
    TechDraw::ReferenceVector refs = dim->getReferences2d();
    for (auto& guess : m_guesses) {
        if (guess.first >= 0 && guess.first < int(refs.size())) {
            refs.at(guess.first).setSubName(guess.second.element);
        }
    }
    dropGuesses();
    if (m_steps->isOn()) {
        m_steps->step();
    }
    dim->setReferences2d(refs);
    if (m_steps->isOn()) {
        // the step named for what the user did, not "Edit <Label>"
        App::Document* doc = dim->getDocument();
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid, doc);
        if (tid) {
            doc->renameTransaction(QT_TRANSLATE_NOOP("Command", "Accept guessed reference"), tid);
        }
    }
}

void TaskDimension::fillReferences()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    const int current = ui->lwReferences->currentRow();
    ui->lwReferences->clear();
    const std::vector<std::string> subs = dim->References2D.getSubValues();
    for (size_t i = 0; i < subs.size(); i++) {
        if (subs[i].empty()) {
            continue;
        }
        auto guess = m_guesses.find(int(i));
        const bool guessed = guess != m_guesses.end();
        auto item = new QListWidgetItem(
            QString::fromStdString(guessed ? guess->second.element : subs[i]), ui->lwReferences);
        item->setData(Qt::UserRole, int(i));
        if (guessed) {
            item->setForeground(QColor(0xe0, 0x1b, 0x1b));
            item->setToolTip(guessSaid(guess->second));
        }
    }
    // 3D references are listed, not reattached here: they are picked in the
    // model's view (TechDraw_DimensionRepair)
    const std::vector<App::DocumentObject*> objs = dim->References3D.getValues();
    const std::vector<std::string> subs3d = dim->References3D.getSubValues();
    for (size_t i = 0; i < objs.size() && i < subs3d.size(); i++) {
        if (!objs[i]) {
            continue;
        }
        auto item = new QListWidgetItem(
            QStringLiteral("%1: %2").arg(QString::fromUtf8(objs[i]->Label.getValue()),
                                         QString::fromStdString(subs3d[i])),
            ui->lwReferences);
        item->setFlags(item->flags() & ~(Qt::ItemIsSelectable | Qt::ItemIsEnabled));
        item->setToolTip(tr("A 3D reference: change it with Repair Dimension"));
    }
    if (current >= 0 && current < ui->lwReferences->count()) {
        ui->lwReferences->setCurrentRow(current);
    }
    else if (!m_guesses.empty()) {
        // the one guessed, ready for Reattach
        for (int row = 0; row < ui->lwReferences->count(); row++) {
            if (ui->lwReferences->item(row)->data(Qt::UserRole).toInt()
                == m_guesses.begin()->first) {
                ui->lwReferences->setCurrentRow(row);
                break;
            }
        }
    }
}

//! What the panel says of a dimension in error: what the edit guessed, or
//! what is missing with nothing to guess -- not the recompute's error again,
//! which the tree, its tool tip and the status bar say (the user, 2026-12-13:
//! "when editing the error dimension, i don't think it make sense to repeat
//! the same error message in the edit panel"); any other error as it is.
void TaskDimension::showMessage()
{
    auto dim = getDim();
    QString header;
    QStringList lines;
    if (dim && !m_guesses.empty()) {
        header = m_guesses.size() == 1 ? tr("Reference guessed") : tr("References guessed");
        lines << guessesSaid(m_guesses);
    }
    if (dim && dim->isError()) {
        // missing, and nothing guessed for it: marked missing by the
        // recompute, or its element gone from the view ("the view has no
        // Edge8 now") -- neither its name, its number nor its shape found
        const TechDraw::ReferenceVector refs = dim->getReferences2d();
        const std::vector<std::string> marked = dim->MissingReferences.getValues();
        QStringList missing;
        for (size_t i = 0; i < refs.size(); i++) {
            const std::string sub = refs[i].getSubName();
            if (sub.empty() || m_guesses.count(int(i))) {
                continue;
            }
            // a view that drew nothing has none of its elements: not missing
            auto view = dynamic_cast<TechDraw::DrawViewPart*>(refs[i].getObject());
            if (std::find(marked.begin(), marked.end(), sub) != marked.end()
                || (view && view->hasGeometry() && !refs[i].isValid())) {
                missing << QString::fromStdString(sub);
            }
        }
        if (!missing.isEmpty()) {
            if (header.isEmpty()) {
                header = missing.size() == 1 ? tr("Reference missing") : tr("References missing");
            }
            lines << (missing.size() == 1
                          ? tr("%1: the element it was made on is missing (neither its name nor "
                               "its shape is found). Pick the element with Reattach, or Cancel "
                               "to leave the dimension as it was.")
                          : tr("%1: the elements they were made on are missing (neither their "
                               "names nor their shapes are found). Pick the elements with "
                               "Reattach, or Cancel to leave the dimension as it was."))
                         .arg(missing.join(QStringLiteral(", ")));
        }
        if (header.isEmpty()) {
            const char* status = dim->getStatusString();
            header = tr("Recompute failed");
            lines << QString::fromUtf8(status ? status : "");
        }
    }
    QString text;
    if (!header.isEmpty()) {
        for (auto& line : lines) {
            line = line.toHtmlEscaped();
        }
        text = QStringLiteral("<font color='red'>%1<br/>%2</font>")
                   .arg(header.toHtmlEscaped(), lines.join(QStringLiteral("<br/>")));
    }
    ui->lMessage->setText(text);
    ui->lMessage->setVisible(!text.isEmpty());
}

void TaskDimension::onReattachToggled(bool checked)
{
    if (checked) {
        if (!TaskReferenceList::reattachRow(ui->lwReferences)) {
            QSignalBlocker block(ui->pbReattach);
            ui->pbReattach->setChecked(false);
            QMessageBox::warning(Gui::getMainWindow(), tr("No reference selected"),
                                 tr("Select the reference to reattach first."));
            return;
        }
        // the next element picked is the one taken
        Gui::Selection().clearSelection();
    }
}

void TaskDimension::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (msg.Type != Gui::SelectionChanges::AddSelection || !ui->pbReattach->isChecked()) {
        return;
    }
    auto dim = getDim();
    auto item = ui->lwReferences->currentItem();
    if (!dim || !item || !msg.pObjectName || !msg.pSubName) {
        return;
    }
    TechDraw::DrawViewPart* dvp = dim->getViewPart();
    std::string sub(msg.pSubName);
    std::string::size_type dot = sub.rfind('.');
    if (dot != std::string::npos) {
        sub = sub.substr(dot + 1);
    }
    const std::string kind = DrawUtil::getGeomTypeFromName(sub);
    if (!dvp || dvp->getDocument() != dim->getDocument()
        || std::string(msg.pDocName ? msg.pDocName : "") != dim->getDocument()->getName()
        || std::string(msg.pObjectName) != dvp->getNameInDocument()
        || (kind != "Edge" && kind != "Vertex")) {
        // not an element of the dimension's view: wait for one, and say so
        // -- not silently (register 305)
        Gui::getMainWindow()->showMessage(
            tr("Reattach: pick an edge or a vertex of %1")
                .arg(dvp ? QString::fromUtf8(dvp->Label.getValue()) : tr("the dimension's view")),
            5000);
        return;
    }
    const int index = item->data(Qt::UserRole).toInt();
    TechDraw::ReferenceVector refs = dim->getReferences2d();
    if (index < 0 || index >= int(refs.size())) {
        return;
    }
    {
        QSignalBlocker block(ui->pbReattach);
        ui->pbReattach->setChecked(false);
    }
    // The element it is on picked again: nothing to change -- said, not
    // silently -- unless it is the one guessed for it, which the pick
    // accepts (the reporter: "Why after reattach to Edge13 by selecting in
    // the page no longer corrects the dimension now")
    if (refs.at(index).getSubName() == sub && !m_guesses.count(index)) {
        // the words of the hatch panel's (dwin, 2026-12-13)
        Gui::getMainWindow()->showMessage(
            tr("Reattach: already on %1, nothing changed").arg(QString::fromStdString(sub)), 5000);
        return;
    }
    if (m_steps->isOn()) {
        m_steps->step();
    }
    refs.at(index).setSubName(sub);
    // what was guessed is settled for this one
    m_guesses.erase(index);
    showGuesses();
    dim->setReferences2d(refs);
    recomputeFeature();
}

TaskDimension::~TaskDimension()
{
}

bool TaskDimension::accept()
{
    acceptGuesses();
    if (m_steps->isOn()) {
        // Each change was a step: the one open is committed, and the edit
        // ended -- this one, of the several there may be
        m_steps->close();
        recomputeFeature();
        m_steps->endEdit();
        return true;
    }
    Gui::Document* doc = m_dimensionVP->getDocument();
    Gui::Command::updateActive();
    Gui::Command::commitCommand();
    doc->resetEdit();

    return true;
}

bool TaskDimension::reject()
{
    // a guess changed nothing: dropped, the dimension is as it was
    dropGuesses();
    // Its own steps taken back, and no other view's
    if (m_steps->reject()) {
        recomputeFeature();
        m_parent->updateView(true);
        return true;
    }
    Gui::Document* doc = m_dimensionVP->getDocument();
    doc->abortCommand();
    recomputeFeature();
    m_parent->updateView(true);
    doc->resetEdit();

    return true;
}

bool TaskDimension::holdsTransaction() const
{
    return !m_steps->isOn();
}

void TaskDimension::recomputeFeature()
{
    App::DocumentObject* objVP = m_dimensionVP->getObject();
    assert(objVP);
    objVP->getDocument()->recomputeFeature(objVP);
    fillReferences();
    showMessage();
}

void TaskDimension::onTheoreticallyExactChanged()
{
    m_parent->getDimFeat()->TheoreticalExact.setValue(ui->cbTheoreticallyExact->isChecked());
    // if TheoreticalExact disable tolerances and set them to zero
    if (ui->cbTheoreticallyExact->isChecked()) {
        ui->qsbOvertolerance->setValue(0.0);
        ui->qsbUndertolerance->setValue(0.0);
        ui->cbEqualTolerance->setDisabled(true);
        ui->qsbOvertolerance->setDisabled(true);
        ui->qsbUndertolerance->setDisabled(true);
        ui->leFormatSpecifierOverTolerance->setDisabled(true);
        ui->leFormatSpecifierUnderTolerance->setDisabled(true);
        ui->cbArbitraryTolerances->setDisabled(true);
        ui->cbArbitraryTolerances->setChecked(false);
    }
    else {
        ui->cbEqualTolerance->setDisabled(false);
        ui->qsbOvertolerance->setDisabled(false);
        ui->leFormatSpecifierOverTolerance->setDisabled(false);
        ui->cbArbitraryTolerances->setDisabled(false);
        if (!ui->cbEqualTolerance->isChecked()) {
            ui->qsbUndertolerance->setDisabled(false);
            ui->leFormatSpecifierUnderTolerance->setDisabled(false);
        }
    }
    recomputeFeature();
}

void TaskDimension::onEqualToleranceChanged()
{
    m_parent->getDimFeat()->EqualTolerance.setValue(ui->cbEqualTolerance->isChecked());
    // if EqualTolerance set negated overtolerance for untertolerance
    // then also the OverTolerance must be positive
    if (ui->cbEqualTolerance->isChecked()) {
        // if OverTolerance is negative or zero, first set it to zero
        if (ui->qsbOvertolerance->value().getValue() < 0)
            ui->qsbOvertolerance->setValue(0.0);
        ui->qsbOvertolerance->setMinimum(0.0);
        ui->qsbUndertolerance->setValue(-1.0 * ui->qsbOvertolerance->value().getValue());
        ui->qsbUndertolerance->setUnit(ui->qsbOvertolerance->value().getUnit());
        ui->qsbUndertolerance->setDisabled(true);
        ui->leFormatSpecifierUnderTolerance->setDisabled(true);
    }
    else {
        ui->qsbOvertolerance->setMinimum(-DBL_MAX);
        if (!ui->cbTheoreticallyExact->isChecked()) {
            ui->qsbUndertolerance->setDisabled(false);
            ui->leFormatSpecifierUnderTolerance->setDisabled(false);
        }
    }
    recomputeFeature();
}

void TaskDimension::onOvertoleranceChanged()
{
    m_parent->getDimFeat()->OverTolerance.setValue(ui->qsbOvertolerance->value().getValue());
    // if EqualTolerance set negated overtolerance for untertolerance
    if (ui->cbEqualTolerance->isChecked()) {
        ui->qsbUndertolerance->setValue(-1.0 * ui->qsbOvertolerance->value().getValue());
        ui->qsbUndertolerance->setUnit(ui->qsbOvertolerance->value().getUnit());
    }
    recomputeFeature();
}

void TaskDimension::onUndertoleranceChanged()
{
    m_parent->getDimFeat()->UnderTolerance.setValue(ui->qsbUndertolerance->value().getValue());
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierChanged()
{
    m_parent->getDimFeat()->FormatSpec.setValue(ui->leFormatSpecifier->text().toUtf8().constData());
    recomputeFeature();
}

void TaskDimension::onArbitraryChanged()
{
    m_parent->getDimFeat()->Arbitrary.setValue(ui->cbArbitrary->isChecked());
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierOverToleranceChanged()
{
//    Base::Console().Message("TD::onFormatSpecifierOverToleranceChanged()\n");
    // if (m_blockToleranceLoop) { return; }
    m_parent->getDimFeat()->FormatSpecOverTolerance.setValue(ui->leFormatSpecifierOverTolerance->text().toUtf8().constData());
    if (ui->cbArbitraryTolerances->isChecked() ) {
        // Don't do anything else if tolerance is Arbitrary
        recomputeFeature();
        return;
    }

    if (ui->cbEqualTolerance->isChecked()) {
        // the under tolerance has to match this one
        ui->leFormatSpecifierUnderTolerance->setText(ui->leFormatSpecifierOverTolerance->text());
        m_parent->getDimFeat()->FormatSpecUnderTolerance.setValue(ui->leFormatSpecifierUnderTolerance->text().toUtf8().constData());
    }
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierUnderToleranceChanged()
{
//    Base::Console().Message("TD::onFormatSpecifierUnderToleranceChanged()\n");
    m_parent->getDimFeat()->FormatSpecUnderTolerance.setValue(ui->leFormatSpecifierUnderTolerance->text().toUtf8().constData());
    if (ui->cbArbitraryTolerances->isChecked() ) {
        // Don't do anything else if tolerance is Arbitrary
        recomputeFeature();
        return;
    }
    if (ui->cbEqualTolerance->isChecked()) {
        // if EqualTolerance is checked, then underTolerance is disabled, so this shouldn't happen!
        // the over tolerance has to match this one
        ui->leFormatSpecifierOverTolerance->setText(ui->leFormatSpecifierUnderTolerance->text());
        m_parent->getDimFeat()->FormatSpecOverTolerance.setValue(ui->leFormatSpecifierOverTolerance->text().toUtf8().constData());
    }
    recomputeFeature();
}

void TaskDimension::onArbitraryTolerancesChanged()
{
    m_parent->getDimFeat()->ArbitraryTolerances.setValue(ui->cbArbitraryTolerances->isChecked());
    recomputeFeature();
}

void TaskDimension::onFlipArrowheadsChanged()
{
    m_dimensionVP->FlipArrowheads.setValue(ui->cbArrowheads->isChecked());
    recomputeFeature();
}

void TaskDimension::onColorChanged()
{
    App::Color ac;
    ac.setValue<QColor>(ui->dimensionColor->color());
    m_dimensionVP->Color.setValue(ac);
    recomputeFeature();
}

void TaskDimension::onFontsizeChanged()
{
    m_dimensionVP->Fontsize.setValue(ui->qsbFontSize->value().getValue());
    recomputeFeature();
}

void TaskDimension::onDrawingStyleChanged()
{
    m_dimensionVP->StandardAndStyle.setValue(ui->comboDrawingStyle->currentIndex());
    recomputeFeature();
}

void TaskDimension::onOverrideToggled()
{
    m_parent->getDimFeat()->AngleOverride.setValue(ui->rbOverride->isChecked());
    recomputeFeature();

}

void TaskDimension::onDimAngleChanged()
{
    m_parent->getDimFeat()->LineAngle.setValue(ui->dsbDimAngle->value());
    recomputeFeature();
}

void TaskDimension::onExtAngleChanged()
{
    m_parent->getDimFeat()->ExtensionAngle.setValue(ui->dsbExtAngle->value());
    recomputeFeature();
}

void TaskDimension::onDimUseDefaultClicked()
{
    pointPair points = m_parent->getDimFeat()->getLinearPoints();
    //duplicate coordinate conversion logic from QGIViewDimension
    Base::Vector2d first2(points.first().x, -points.first().y);
    Base::Vector2d second2(points.second().x, -points.second().y);
    double lineAngle = (second2 - first2).Angle();
    ui->dsbDimAngle->setValue(lineAngle * 180.0 / M_PI);
}

void TaskDimension::onDimUseSelectionClicked()
{
    std::pair<double, bool> result = getAngleFromSelection();
    if (result.second) {
        ui->dsbDimAngle->setValue(result.first * 180.0 / M_PI);
    }
}

void TaskDimension::onExtUseDefaultClicked()
{
    pointPair points = m_parent->getDimFeat()->getLinearPoints();
    //duplicate coordinate conversion logic from QGIViewDimension
    Base::Vector2d first2(points.first().x, -points.first().y);
    Base::Vector2d second2(points.second().x, -points.second().y);
    Base::Vector2d lineDirection = second2 - first2;
    Base::Vector2d extensionDirection(-lineDirection.y, lineDirection.x);
    double extensionAngle = extensionDirection.Angle();
    ui->dsbExtAngle->setValue(extensionAngle * 180.0 / M_PI);
}
void TaskDimension::onExtUseSelectionClicked()
{
    std::pair<double, bool> result = getAngleFromSelection();
    if (result.second) {
        ui->dsbExtAngle->setValue(result.first * 180.0 / M_PI);
    }
}

std::pair<double, bool> TaskDimension::getAngleFromSelection()
{
    std::pair<double, bool> result;
    result.first = 0.0;
    result.second = true;
    std::vector<Gui::SelectionObject> selection = Gui::Selection().getSelectionEx();
    TechDraw::DrawViewPart * objFeat = nullptr;
    std::vector<std::string> SubNames;
    if (!selection.empty()) {
        objFeat = static_cast<TechDraw::DrawViewPart*> (selection.front().getObject());
        SubNames = selection.front().getSubNames();
        if (SubNames.size() == 2) {             //expecting Vertices
            std::string geomName0 = DrawUtil::getGeomTypeFromName(SubNames[0]);
            int geomIndex0 = DrawUtil::getIndexFromName(SubNames[0]);
            std::string geomName1 = DrawUtil::getGeomTypeFromName(SubNames[1]);
            int geomIndex1 = DrawUtil::getIndexFromName(SubNames[1]);
            if ((geomName0 == "Vertex") && (geomName1 == "Vertex"))  {
                TechDraw::VertexPtr v0 = objFeat->getProjVertexByIndex(geomIndex0);
                TechDraw::VertexPtr v1 = objFeat->getProjVertexByIndex(geomIndex1);
                Base::Vector2d v02(v0->point().x, -v0->point().y);
                Base::Vector2d v12(v1->point().x, -v1->point().y);
                result.first = (v12 - v02).Angle();
                return result;
            }
        } else if (SubNames.size() == 1) {      //expecting Edge
            std::string geomName0 = DrawUtil::getGeomTypeFromName(SubNames[0]);
            int geomIndex0 = DrawUtil::getIndexFromName(SubNames[0]);
            if (geomName0 == "Edge") {
                TechDraw::BaseGeomPtr edge = objFeat->getGeomByIndex(geomIndex0);
                Base::Vector2d v02(edge->getStartPoint().x, -edge->getStartPoint().y);
                Base::Vector2d v12(edge->getEndPoint().x, -edge->getEndPoint().y);
                result.first = (v12 - v02).Angle();
                return result;
            }
        }
    }

    QMessageBox::warning(Gui::getMainWindow(), QObject::tr("Incorrect Selection"),
                                               QObject::tr("Select 2 Vertexes or 1 Edge"));
    result.second = false;
    return result;
}

/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
TaskDlgDimension::TaskDlgDimension(QGIViewDimension *parent, ViewProviderDimension *dimensionVP) :
    TaskDialog()
{
    widget  = new TaskDimension(parent, dimensionVP);
    taskbox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("TechDraw_Dimension"), widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
    // Not when each change is a step: an undo of one is no end of the
    // edit, and its own Cancel undoes
    setAutoCloseOnTransactionChange(widget->holdsTransaction());
}

TaskDlgDimension::~TaskDlgDimension()
{
}

void TaskDlgDimension::update()
{
}

//==== calls from the TaskView ===============================================================
void TaskDlgDimension::open()
{
}

void TaskDlgDimension::clicked(int i)
{
    Q_UNUSED(i);
}

bool TaskDlgDimension::accept()
{
    widget->accept();
    return true;
}

bool TaskDlgDimension::reject()
{
    widget->reject();
    return true;
}

bool TaskDlgDimension::holdsTransaction() const
{
    return widget->holdsTransaction();
}

#include "moc_TaskDimension.cpp"
