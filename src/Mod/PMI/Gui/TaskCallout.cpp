// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#include <QCheckBox>
#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSpinBox>
#include <QTimer>

#include <App/Document.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Callout.h>
#include <Mod/PMI/App/Dimension.h>
#include <Mod/PMI/App/GeometricTolerance.h>
#include <Mod/PMI/App/Note.h>

#include <Mod/PMI/Gui/PMIGuiParams.h>

#include "PropertyExactUnitItem.h"
#include "TaskCallout.h"
#include "TaskGeometricTolerance.h"
#include "ViewProviderCallout.h"

using namespace PMIGui;

namespace
{
/// A number's field: shown whole, as the drawing gives it (register 724)
QDoubleSpinBox* number(QWidget* parent, const char* name, double low, double high, double step,
                       const QString& unit)
{
    auto box = new ExactSpinBox(parent);
    box->setObjectName(QString::fromLatin1(name));
    box->setRange(low, high);
    box->setSingleStep(step);
    if (!unit.isEmpty()) {
        box->setSuffix(QStringLiteral(" ") + unit);
    }
    return box;
}

/// Why a dimension shows no deviations, for their fields; empty when it does
QString noDeviations(const PMI::Dimension* dim)
{
    if (dim->Reference.getValue()) {
        return TaskCallout::tr("A reference dimension is shown in parentheses, without a "
                           "tolerance. Switch Reference off in its properties to give it "
                           "deviations.");
    }
    if (dim->Basic.getValue()) {
        return TaskCallout::tr("A basic dimension is theoretically exact and shown in a box, "
                           "without a tolerance. Switch Basic off in its properties to give "
                           "it deviations.");
    }
    if (!dim->Fit.getStrValue().empty()) {
        return TaskCallout::tr("This dimension shows its fit, %1, in place of deviations. Empty "
                           "Fit in its properties to give it deviations.")
            .arg(QString::fromUtf8(dim->Fit.getValue()));
    }
    return {};
}

QStringList lines(const std::vector<std::string>& text)
{
    QStringList res;
    for (auto& line : text) {
        res << QString::fromUtf8(line.c_str());
    }
    return res;
}
}  // namespace

TaskCallout::TaskCallout(PMI::Callout* obj, QWidget* parent)
    : QWidget(parent)
    , _obj(obj)
{
    setObjectName(QStringLiteral("PMITaskCallout"));
    // Which annotation the panel is for: its name in the document
    setProperty("annotation", QString::fromUtf8(obj->getNameInDocument()));
    auto form = new QFormLayout(this);

    if (auto dim = freecad_cast<PMI::Dimension*>(obj)) {
        const QString unit = QString::fromUtf8(dim->Upper.getUnit().getString().c_str());
        _upper = number(this, "upper", -1e6, 1e6, 0.01, unit);
        form->addRow(tr("Upper deviation"), _upper);
        connect(_upper, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->Upper.setValue(v);
                changed();
            }
        });
        _lower = number(this, "lower", -1e6, 1e6, 0.01, unit);
        form->addRow(tr("Lower deviation"), _lower);
        connect(_lower, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->Lower.setValue(v);
                changed();
            }
        });
        _decimals = new QSpinBox(this);
        _decimals->setObjectName(QStringLiteral("decimals"));
        _decimals->setRange(-1, 8);
        _decimals->setSpecialValueText(tr("As the part's other annotations"));
        _decimals->setToolTip(tr("Decimal places of the value shown. At the lowest setting the "
                                 "dimension follows the part's annotation set."));
        form->addRow(tr("Decimals"), _decimals);
        connect(_decimals, qOverload<int>(&QSpinBox::valueChanged), this, [this](int v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->DecimalPlaces.setValue(v);
                changed();
            }
        });
    }
    if (freecad_cast<PMI::Note*>(obj)) {
        _text = new QPlainTextEdit(this);
        _text->setObjectName(QStringLiteral("text"));
        _text->setTabChangesFocus(true);
        _text->setFixedHeight(_text->fontMetrics().lineSpacing() * 5 + 12);
        _text->setToolTip(tr("The note's text, one line of the note per line here."));
        form->addRow(tr("Text"), _text);
        connect(_text, &QPlainTextEdit::textChanged, this, [this]() {
            auto note = freecad_cast<PMI::Note*>(object());
            if (_filling || !note) {
                return;
            }
            std::vector<std::string> text;
            for (auto& line : _text->toPlainText().split(QLatin1Char('\n'))) {
                text.emplace_back(line.toUtf8().constData());
            }
            if (text != note->Text.getValues()) {
                note->Text.setValues(text);
                changed();
            }
        });
    }

    _textHeight = number(this, "textHeight", 0.001, 1000.0, 0.5, QStringLiteral("mm"));
    _textHeight->setToolTip(tr("The height of a capital letter of this annotation, in the "
                               "model's own size."));
    form->addRow(tr("Text height"), _textHeight);
    connect(_textHeight, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
        auto obj = object();
        if (!_filling && obj) {
            obj->TextHeight.setValue(v);
            _heightGiven = true;
            changed();
        }
    });
    auto all = new QPushButton(tr("Apply to all in this part"), this);
    all->setObjectName(QStringLiteral("applyToAll"));
    all->setToolTip(tr("Gives every annotation of this part this text height. It is part of "
                       "this panel's undo step: Cancel puts them all back."));
    form->addRow(QString(), all);
    connect(all, &QPushButton::clicked, this, [this]() { applyToAll(); });
    _autoPlace = new QCheckBox(tr("Automatic position"), this);
    _autoPlace->setObjectName(QStringLiteral("autoPlace"));
    _autoPlace->setToolTip(tr("Placed from what it is on, clear of the other annotations. "
                              "Switched off once you move it; switch it on to have it placed "
                              "again."));
    form->addRow(QString(), _autoPlace);
    connect(_autoPlace, &QCheckBox::toggled, this, [this](bool on) {
        auto obj = object();
        if (!_filling && obj) {
            obj->AutoPlace.setValue(on);
            changed();
        }
    });

    fill();
}

PMI::Callout* TaskCallout::object() const
{
    return freecad_cast<PMI::Callout*>(_obj.getObject());
}

void TaskCallout::fill()
{
    auto obj = object();
    if (!obj) {
        return;
    }
    _filling = true;
    if (auto dim = freecad_cast<PMI::Dimension*>(obj)) {
        _upper->setValue(dim->Upper.getValue());
        _lower->setValue(dim->Lower.getValue());
        _decimals->setValue(static_cast<int>(dim->DecimalPlaces.getValue()));
        // Not shown by a dimension with a fit, a basic or a reference one:
        // typing them would be without effect
        const QString why = noDeviations(dim);
        _upper->setEnabled(why.isEmpty());
        _lower->setEnabled(why.isEmpty());
        _upper->setToolTip(why.isEmpty()
                               ? tr("How much larger than the value shown the size may be. "
                                    "With the lower deviation at 0 as well, no tolerance is "
                                    "shown.")
                               : why);
        _lower->setToolTip(why.isEmpty()
                               ? tr("How much smaller than the value shown the size may be, "
                                    "as a negative number: -0.1 for 0.1 below.")
                               : why);
    }
    if (auto note = freecad_cast<PMI::Note*>(obj)) {
        const QString text = lines(note->Text.getValues()).join(QLatin1Char('\n'));
        if (_text->toPlainText() != text) {
            _text->setPlainText(text);
        }
    }
    _textHeight->setValue(obj->TextHeight.getValue());
    _autoPlace->setChecked(obj->AutoPlace.getValue());
    _filling = false;
}

void TaskCallout::typeText()
{
    if (_text) {
        // Once the panel is shown
        QTimer::singleShot(0, _text, [text = _text]() {
            text->setFocus();
            text->selectAll();
        });
    }
}

double TaskCallout::givenTextHeight() const
{
    auto obj = object();
    return _heightGiven && obj ? obj->TextHeight.getValue() : 0.0;
}

void TaskCallout::applyToAll()
{
    auto obj = object();
    auto set = obj ? obj->getSet() : nullptr;
    if (!set) {
        return;
    }
    const double height = obj->TextHeight.getValue();
    std::vector<PMI::Callout*> changed;
    for (auto member : set->Group.getValues()) {
        auto other = freecad_cast<PMI::Callout*>(member);
        if (other && other != obj && other->TextHeight.getValue() != height) {
            other->TextHeight.setValue(height);
            changed.push_back(other);
        }
    }
    _heightGiven = true;
    // Each with what is stacked under it; one stacked itself is drawn again
    // with the one it is under, and once more here does no harm
    for (auto other : changed) {
        ViewProviderCallout::redraw(other);
    }
}

void TaskCallout::changed()
{
    // With what is stacked under it, which follows its size
    ViewProviderCallout::redraw(object());
}

// ---- the dialog ----

TaskDlgCallout::TaskDlgCallout(PMI::Callout* obj, bool made)
    : _obj(obj)
{
    const char* command = QT_TRANSLATE_NOOP("Command", "Edit annotation");
    if (auto gt = freecad_cast<PMI::GeometricTolerance*>(obj)) {
        auto frame = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("PMI_GeometricTolerance"),
                                                tr("Feature control frame"), true, nullptr);
        frame->groupLayout()->addWidget(new TaskGeometricTolerance(gt));
        Content.push_back(frame);
        command = QT_TRANSLATE_NOOP("Command", "Edit geometric tolerance");
    }
    _widget = new TaskCallout(obj);
    auto box =
        new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap(ViewProviderCallout::iconName(obj)),
                                   tr("Annotation"), true, nullptr);
    box->groupLayout()->addWidget(_widget);
    Content.push_back(box);
    if (made) {
        // The step of the command that made it is still open: the panel
        // goes on in it
        _widget->typeText();
    }
    else {
        Gui::Command::openCommand(command);
    }
}

void TaskDlgCallout::refill()
{
    _widget->fill();
}

void TaskDlgCallout::keep()
{
    if (_ended) {
        return;
    }
    _ended = true;
    if (auto obj = _obj.getObject()) {
        obj->getDocument()->recompute();
    }
    Gui::Command::commitCommand();
    // The size given here is the size of the next ones
    const double height = _widget->givenTextHeight();
    if (height > 0.0) {
        PMIGuiParams::setTextHeight(height);
    }
}

bool TaskDlgCallout::accept()
{
    keep();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    return true;
}

bool TaskDlgCallout::reject()
{
    _ended = true;
    Gui::Command::abortCommand();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    if (auto obj = _obj.getObject()) {
        obj->getDocument()->recompute();
    }
    return true;
}

#include "moc_TaskCallout.cpp"
