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
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection.h>
#include <Gui/SelectionObject.h>
#include <Gui/Tools.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include "ui_TaskDimension.h"
#include "TaskDimension.h"
#include "DimensionValidators.h"
#include "ReattachPicker.h"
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
/// The sets of references a dimension's type is made of, as the command
/// making it checks a selection (CommandCreateDims.cpp)
struct SetForm
{
    StringVector kinds;
    std::vector<int> minimum;
    std::vector<DimensionGeometryType> accepted;
    /// The most it takes
    size_t full = 0;
    /// The dimension, and what is picked for it, as the status bar says them
    QString noun;
    QString empty;
};

bool setFormOf(const std::string& type, SetForm& form)
{
    using namespace TechDraw;
    const QString pickDistance = QCoreApplication::translate(
        "TechDrawGui::TaskDimension", "an edge, two edges, two vertices, or an edge and a vertex");
    if (type == "Distance" || type == "DistanceX" || type == "DistanceY") {
        form.kinds = {"Edge", "Vertex"};
        form.minimum = {1, 2};
        if (type == "Distance") {
            form.accepted = {isVertical, isHorizontal, isDiagonal, isHybrid};
            form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "distance");
        }
        else if (type == "DistanceX") {
            form.accepted = {isHorizontal, isDiagonal, isHybrid};
            form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "horizontal distance");
        }
        else {
            form.accepted = {isVertical, isDiagonal, isHybrid};
            form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "vertical distance");
        }
        form.full = 2;
        form.empty = pickDistance;
        return true;
    }
    if (type == "Radius" || type == "Diameter") {
        form.kinds = {"Edge"};
        form.minimum = {1};
        form.accepted = {isCircle, isEllipse, isBSplineCircle};
        form.full = 1;
        form.noun = type == "Radius" ? QCoreApplication::translate("TechDrawGui::TaskDimension", "radius")
                                     : QCoreApplication::translate("TechDrawGui::TaskDimension", "diameter");
        form.empty = QCoreApplication::translate("TechDrawGui::TaskDimension", "a circle or an arc");
        return true;
    }
    if (type == "Angle") {
        form.kinds = {"Edge"};
        form.minimum = {2};
        form.accepted = {isAngle};
        form.full = 2;
        form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "angle");
        form.empty = QCoreApplication::translate("TechDrawGui::TaskDimension", "two edges, not parallel");
        return true;
    }
    if (type == "Angle3Pt") {
        form.kinds = {"Vertex"};
        form.minimum = {3};
        form.accepted = {isAngle3Pt};
        form.full = 3;
        form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "angle");
        form.empty =
            QCoreApplication::translate("TechDrawGui::TaskDimension", "three vertices, the corner second");
        return true;
    }
    if (type == "Area") {
        // one face, and only a face (register 542); the validators know no
        // faces, checkSet() checks it is the view's
        form.kinds = {"Face"};
        form.minimum = {1};
        form.full = 1;
        form.noun = QCoreApplication::translate("TechDrawGui::TaskDimension", "area");
        form.empty = QCoreApplication::translate("TechDrawGui::TaskDimension", "a face");
        return true;
    }
    // DistanceZ: of 3D references, not picked on the page
    return false;
}

/// What `subs`, picked on `dim`'s view, make for it (ReattachPicker)
ReattachPicker::SetVerdict checkSet(TechDraw::DrawViewDimension* dim,
                                    const std::vector<std::string>& subs)
{
    ReattachPicker::SetVerdict verdict;
    SetForm form;
    TechDraw::DrawViewPart* dvp = dim ? dim->getViewPart() : nullptr;
    if (!dvp || !setFormOf(dim->Type.getValueAsString(), form)) {
        verdict.refused = true;
        return verdict;
    }
    const QString view = QString::fromUtf8(dvp->Label.getValue());
    if (subs.empty()) {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension", "Reattach: pick the new references for the %1 on %2: %3")
                           .arg(form.noun, view, form.empty);
        return verdict;
    }
    QStringList names;
    for (const std::string& sub : subs) {
        names << QString::fromStdString(sub);
    }
    const QString last = names.back();
    names.pop_back();
    const QString others = names.join(QStringLiteral(", "));
    const std::string kind = TechDraw::DrawUtil::getGeomTypeFromName(subs.back());
    bool valid = false;
    if (kind == "Face" && std::find(form.kinds.begin(), form.kinds.end(), kind) != form.kinds.end()) {
        // an area's face: one, of the view
        const int index = TechDraw::DrawUtil::getIndexFromName(subs.back());
        valid = subs.size() == 1 && index >= 0
            && size_t(index) < dvp->getFaceGeometry().size();
        if (!valid) {
            verdict.refused = true;
        }
    }
    else if (std::find(form.kinds.begin(), form.kinds.end(), kind) != form.kinds.end()) {
        TechDraw::ReferenceVector refs;
        for (const std::string& sub : subs) {
            refs.emplace_back(dvp, sub);
        }
        try {
            valid = TechDraw::validateDimSelection(refs, form.kinds, form.minimum, form.accepted)
                != TechDraw::isInvalid;
        }
        catch (const Base::Exception&) {
            valid = false;
        }
    }
    else {
        // never part of this type's set
        verdict.refused = true;
    }
    if (!verdict.refused && !valid && subs.size() >= form.full) {
        verdict.refused = true;
    }
    if (verdict.refused) {
        verdict.said = others.isEmpty()
            ? QCoreApplication::translate("TechDrawGui::TaskDimension",
                                          "Reattach: %1 makes no %2; pick %3")
                  .arg(last, form.noun, form.empty)
            : QCoreApplication::translate("TechDrawGui::TaskDimension",
                                          "Reattach: %1 with %2 makes no %3; pick another")
                  .arg(last, others, form.noun);
        return verdict;
    }
    const QString picked = (others.isEmpty() ? QStringList{last} : QStringList{others, last})
                               .join(QStringLiteral(", "));
    verdict.valid = valid;
    verdict.full = valid && subs.size() >= form.full;
    if (verdict.full) {
        verdict.said = QCoreApplication::translate("TechDrawGui::TaskDimension", "Reattach: the %1 is on %2")
                           .arg(form.noun, picked);
    }
    else if (valid) {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension",
                           "Reattach: %1 is enough for a %2: pick one more to measure between "
                           "two, or press Reattach or Esc to finish")
                           .arg(picked, form.noun);
    }
    else if (form.kinds.size() > 1) {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension",
                           "Reattach: %1 picked: pick an edge or a vertex to measure from it")
                           .arg(picked);
    }
    else if (form.full == 2) {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension", "Reattach: %1 picked: pick a second edge, not "
                                            "parallel to it")
                           .arg(picked);
    }
    else if (subs.size() == 1) {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension",
                           "Reattach: %1 picked: pick the corner vertex next, then the third")
                           .arg(picked);
    }
    else {
        verdict.said = QCoreApplication::translate(
                           "TechDrawGui::TaskDimension", "Reattach: %1 picked: pick the third vertex")
                           .arg(picked);
    }
    return verdict;
}
}  // namespace

TaskDimension::TaskDimension(QGIViewDimension *parent, ViewProviderDimension *dimensionVP) :
    ui(new Ui_TaskDimension)
{
    m_dimension = dimensionVP->getObject();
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
    // 3D references are listed, not reattached here: their rows are disabled
    // and not walked (TechDraw_DimensionRepair picks them in the model)
    // an area dimension measures a face, the others edges and vertices
    const bool areaDim = getDim() && getDim()->Type.isValue("Area");
    m_picker = new ReattachPicker(
        ui->lwReferences, ui->pbReattach,
        [this]() -> TechDraw::DrawViewPart* {
            auto dim = getDim();
            return dim ? dim->getViewPart() : nullptr;
        },
        areaDim ? QStringList{QStringLiteral("Face")}
                : QStringList{QStringLiteral("Edge"), QStringLiteral("Vertex")},
        areaDim ? tr("a face") : tr("an edge or a vertex"),
        [this](int index, const std::string& sub) { return reattach(index, sub); }, this);
    // A new set of references gathered from the picks, not replaced one for
    // one: a distance on an edge may become one between two vertices (the
    // user, 2026-12-13, "yes, do it that way"; "so the multiple reference
    // selection is still not in yet?")
    {
        SetForm form;
        auto dim = getDim();
        if (dim && setFormOf(dim->Type.getValueAsString(), form)) {
            m_picker->gatherSets(
                [this](const std::vector<std::string>& subs) { return checkSet(getDim(), subs); },
                [this](const std::vector<std::string>& subs, bool first) {
                    return reattachSet(subs, first);
                });
        }
    }
    fillReferences();
    showMessage();

    if (!m_steps->isOn()) {
        Gui::Document* doc = dimensionVP->getDocument();
        // the step the undo list shows for the whole edit
        doc->openCommand(QT_TRANSLATE_NOOP("Command", "Edit dimension"));
    }
    // once the edit is up, so the change is the edit's: its step, or in the
    // transaction it holds
    QTimer::singleShot(0, this, [this]() { takeGuesses(); });
}

TechDraw::DrawViewDimension* TaskDimension::getDim() const
{
    return dynamic_cast<TechDraw::DrawViewDimension*>(m_dimension.getObject());
}

ViewProviderDimension* TaskDimension::getDimView() const
{
    auto dim = getDim();
    return dim ? dynamic_cast<ViewProviderDimension*>(
               Gui::Application::Instance->getViewProvider(dim))
               : nullptr;
}

void TaskDimension::redraw()
{
    auto vp = getDimView();
    if (auto item = vp ? vp->getQView() : nullptr) {
        item->updateView(true);
    }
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
        redraw();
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
        redraw();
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
    // filled anew: the row Reattach is replacing shown again
    if (m_picker) {
        m_picker->refreshed();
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
            lines << Gui::errorText(status);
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

bool TaskDimension::reattach(int index, const std::string& sub)
{
    auto dim = getDim();
    if (!dim) {
        return false;
    }
    TechDraw::ReferenceVector refs = dim->getReferences2d();
    if (index < 0 || index >= int(refs.size())) {
        return false;
    }
    // The element it is on picked again: nothing to change -- said, not
    // silently -- unless it is the one guessed for it, which the pick
    // accepts (the reporter: "Why after reattach to Edge13 by selecting in
    // the page no longer corrects the dimension now")
    if (refs.at(index).getSubName() == sub && !m_guesses.count(index)) {
        // the words of the hatch panel's (dwin, 2026-12-13)
        Gui::getMainWindow()->showMessage(
            tr("Reattach: already on %1, nothing changed").arg(QString::fromStdString(sub)), 5000);
        return true;
    }
    if (m_steps->isOn()) {
        // a step of its own: several rows put on elements in one go (what
        // was selected before Reattach) are as many steps as rows
        m_steps->close();
        m_steps->step();
    }
    refs.at(index).setSubName(sub);
    // what was guessed is settled for this one
    m_guesses.erase(index);
    showGuesses();
    dim->setReferences2d(refs);
    recomputeFeature();
    return true;
}

bool TaskDimension::reattachSet(const std::vector<std::string>& subs, bool first)
{
    auto dim = getDim();
    TechDraw::DrawViewPart* dvp = dim ? dim->getViewPart() : nullptr;
    if (!dvp) {
        return false;
    }
    if (first) {
        // a step of an earlier press is not this one's to take the place of
        m_pressTid = 0;
    }
    std::vector<std::string> now;
    for (const auto& ref : dim->getReferences2d()) {
        now.push_back(ref.getSubName());
    }
    // The set it is on picked again: nothing to change, and said -- unless
    // something of it is guessed, which the pick accepts
    if (now == subs && m_guesses.empty()) {
        QStringList names;
        for (const std::string& sub : subs) {
            names << QString::fromStdString(sub);
        }
        Gui::getMainWindow()->showMessage(tr("Reattach: already on %1, nothing changed")
                                              .arg(names.join(QStringLiteral(", "))),
                                          5000);
        return true;
    }
    App::Document* doc = dim->getDocument();
    if (m_steps->isOn()) {
        // One press of Reattach is one step, whatever it put on the
        // references: a larger set picked after a smaller one takes its
        // place in the step
        int active = 0;
        App::GetApplication().getActiveTransaction(&active, doc);
        const bool inStep = !first && m_pressTid && active == m_pressTid;
        if (!inStep) {
            if (!first && m_pressTid && !active
                && doc->getTransactionID(/*undo*/ true, 0) == m_pressTid) {
                if (auto vp = getDimView()) {
                    vp->getDocument()->undoOwnSteps({m_pressTid});
                }
            }
            m_steps->close();
            m_steps->step();
        }
    }
    TechDraw::ReferenceVector refs;
    for (const std::string& sub : subs) {
        refs.emplace_back(dvp, sub);
    }
    // what was guessed is settled by the new set
    m_guesses.clear();
    showGuesses();
    dim->setReferences2d(refs);
    if (m_steps->isOn()) {
        int tid = 0;
        App::GetApplication().getActiveTransaction(&tid, doc);
        m_pressTid = tid;
        if (tid) {
            doc->renameTransaction(QT_TRANSLATE_NOOP("Command", "Reattach dimension"), tid);
        }
    }
    recomputeFeature();
    return true;
}

TaskDimension::~TaskDimension()
{
}

bool TaskDimension::accept()
{
    // Picks gathered that make no references yet: said, the panel kept
    // open, so that they are completed or dropped (Esc)
    if (m_picker) {
        const QString waiting = m_picker->waitingFor();
        if (!waiting.isEmpty()) {
            Gui::getMainWindow()->showMessage(waiting, 10000);
            return false;
        }
        m_picker->end();
    }
    acceptGuesses();
    if (m_steps->isOn()) {
        // Each change was a step: the one open is committed, and the edit
        // ended -- this one, of the several there may be
        m_steps->close();
        recomputeFeature();
        m_steps->endEdit();
        return true;
    }
    Gui::Command::updateActive();
    Gui::Command::commitCommand();
    if (auto vp = getDimView()) {
        vp->getDocument()->resetEdit();
    }

    return true;
}

bool TaskDimension::reject()
{
    if (m_picker) {
        m_picker->end();
    }
    // a guess changed nothing: dropped, the dimension is as it was
    dropGuesses();
    // Its own steps taken back, and no other view's
    if (m_steps->reject()) {
        recomputeFeature();
        redraw();
        return true;
    }
    if (Gui::Document* doc = m_dimension.getDocument()
            ? Gui::Application::Instance->getDocument(m_dimension.getDocument())
            : nullptr) {
        doc->abortCommand();
        recomputeFeature();
        redraw();
        doc->resetEdit();
    }

    return true;
}

bool TaskDimension::holdsTransaction() const
{
    return !m_steps->isOn();
}

void TaskDimension::recomputeFeature()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->getDocument()->recomputeFeature(dim);
    fillReferences();
    showMessage();
}

void TaskDimension::onTheoreticallyExactChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->TheoreticalExact.setValue(ui->cbTheoreticallyExact->isChecked());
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
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->EqualTolerance.setValue(ui->cbEqualTolerance->isChecked());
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
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->OverTolerance.setValue(ui->qsbOvertolerance->value().getValue());
    // if EqualTolerance set negated overtolerance for untertolerance
    if (ui->cbEqualTolerance->isChecked()) {
        ui->qsbUndertolerance->setValue(-1.0 * ui->qsbOvertolerance->value().getValue());
        ui->qsbUndertolerance->setUnit(ui->qsbOvertolerance->value().getUnit());
    }
    recomputeFeature();
}

void TaskDimension::onUndertoleranceChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->UnderTolerance.setValue(ui->qsbUndertolerance->value().getValue());
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->FormatSpec.setValue(ui->leFormatSpecifier->text().toUtf8().constData());
    recomputeFeature();
}

void TaskDimension::onArbitraryChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->Arbitrary.setValue(ui->cbArbitrary->isChecked());
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierOverToleranceChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
//    Base::Console().Message("TD::onFormatSpecifierOverToleranceChanged()\n");
    // if (m_blockToleranceLoop) { return; }
    dim->FormatSpecOverTolerance.setValue(ui->leFormatSpecifierOverTolerance->text().toUtf8().constData());
    if (ui->cbArbitraryTolerances->isChecked() ) {
        // Don't do anything else if tolerance is Arbitrary
        recomputeFeature();
        return;
    }

    if (ui->cbEqualTolerance->isChecked()) {
        // the under tolerance has to match this one
        ui->leFormatSpecifierUnderTolerance->setText(ui->leFormatSpecifierOverTolerance->text());
        dim->FormatSpecUnderTolerance.setValue(ui->leFormatSpecifierUnderTolerance->text().toUtf8().constData());
    }
    recomputeFeature();
}

void TaskDimension::onFormatSpecifierUnderToleranceChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
//    Base::Console().Message("TD::onFormatSpecifierUnderToleranceChanged()\n");
    dim->FormatSpecUnderTolerance.setValue(ui->leFormatSpecifierUnderTolerance->text().toUtf8().constData());
    if (ui->cbArbitraryTolerances->isChecked() ) {
        // Don't do anything else if tolerance is Arbitrary
        recomputeFeature();
        return;
    }
    if (ui->cbEqualTolerance->isChecked()) {
        // if EqualTolerance is checked, then underTolerance is disabled, so this shouldn't happen!
        // the over tolerance has to match this one
        ui->leFormatSpecifierOverTolerance->setText(ui->leFormatSpecifierUnderTolerance->text());
        dim->FormatSpecOverTolerance.setValue(ui->leFormatSpecifierOverTolerance->text().toUtf8().constData());
    }
    recomputeFeature();
}

void TaskDimension::onArbitraryTolerancesChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->ArbitraryTolerances.setValue(ui->cbArbitraryTolerances->isChecked());
    recomputeFeature();
}

void TaskDimension::onFlipArrowheadsChanged()
{
    auto vp = getDimView();
    if (!vp) {
        return;
    }
    vp->FlipArrowheads.setValue(ui->cbArrowheads->isChecked());
    recomputeFeature();
}

void TaskDimension::onColorChanged()
{
    auto vp = getDimView();
    if (!vp) {
        return;
    }
    App::Color ac;
    ac.setValue<QColor>(ui->dimensionColor->color());
    vp->Color.setValue(ac);
    recomputeFeature();
}

void TaskDimension::onFontsizeChanged()
{
    auto vp = getDimView();
    if (!vp) {
        return;
    }
    vp->Fontsize.setValue(ui->qsbFontSize->value().getValue());
    recomputeFeature();
}

void TaskDimension::onDrawingStyleChanged()
{
    auto vp = getDimView();
    if (!vp) {
        return;
    }
    vp->StandardAndStyle.setValue(ui->comboDrawingStyle->currentIndex());
    recomputeFeature();
}

void TaskDimension::onOverrideToggled()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->AngleOverride.setValue(ui->rbOverride->isChecked());
    recomputeFeature();

}

void TaskDimension::onDimAngleChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->LineAngle.setValue(ui->dsbDimAngle->value());
    recomputeFeature();
}

void TaskDimension::onExtAngleChanged()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    dim->ExtensionAngle.setValue(ui->dsbExtAngle->value());
    recomputeFeature();
}

void TaskDimension::onDimUseDefaultClicked()
{
    auto dim = getDim();
    if (!dim) {
        return;
    }
    pointPair points = dim->getLinearPoints();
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
    auto dim = getDim();
    if (!dim) {
        return;
    }
    pointPair points = dim->getLinearPoints();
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
    return widget->accept();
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
