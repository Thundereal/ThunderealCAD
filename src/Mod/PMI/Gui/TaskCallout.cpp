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

#include <cmath>

#include <QCheckBox>
#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QPlainTextEdit>
#include <QSpinBox>
#include <QTimer>

#include <App/Document.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/PMI/App/Callout.h>
#include <Mod/PMI/App/Dimension.h>
#include <Mod/PMI/App/GeometricTolerance.h>
#include <Mod/PMI/App/Note.h>

#include "TaskCallout.h"
#include "TaskGeometricTolerance.h"
#include "ViewProviderCallout.h"

using namespace PMIGui;

namespace
{
QDoubleSpinBox* deviation(QWidget* parent, const char* name, const QString& unit)
{
    auto box = new QDoubleSpinBox(parent);
    box->setObjectName(QString::fromLatin1(name));
    box->setRange(-1e6, 1e6);
    box->setDecimals(4);
    box->setSingleStep(0.01);
    if (!unit.isEmpty()) {
        box->setSuffix(QStringLiteral(" ") + unit);
    }
    return box;
}

bool differs(double a, double b)
{
    return std::fabs(a - b) > 1e-12;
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
        _upper = deviation(this, "upper", unit);
        _upper->setToolTip(tr("How much larger than the value shown the size may be. With the "
                              "lower deviation at 0 as well, no tolerance is shown."));
        form->addRow(tr("Upper deviation"), _upper);
        _lower = deviation(this, "lower", unit);
        _lower->setToolTip(tr("How much smaller than the value shown the size may be, as a "
                              "negative number: -0.1 for 0.1 below."));
        form->addRow(tr("Lower deviation"), _lower);
        _decimals = new QSpinBox(this);
        _decimals->setObjectName(QStringLiteral("decimals"));
        _decimals->setRange(-1, 8);
        _decimals->setSpecialValueText(tr("As the part's other annotations"));
        _decimals->setToolTip(tr("Decimal places of the value shown. At the lowest setting the "
                                 "dimension follows the part's annotation set."));
        form->addRow(tr("Decimals"), _decimals);
    }
    if (freecad_cast<PMI::Note*>(obj)) {
        _text = new QPlainTextEdit(this);
        _text->setObjectName(QStringLiteral("text"));
        _text->setTabChangesFocus(true);
        _text->setFixedHeight(_text->fontMetrics().lineSpacing() * 5 + 12);
        _text->setToolTip(tr("The note's text, one line of the note per line here."));
        form->addRow(tr("Text"), _text);
    }

    _textHeight = new QDoubleSpinBox(this);
    _textHeight->setObjectName(QStringLiteral("textHeight"));
    _textHeight->setRange(0.1, 1000.0);
    _textHeight->setDecimals(2);
    _textHeight->setSingleStep(0.5);
    _textHeight->setSuffix(QStringLiteral(" mm"));
    _textHeight->setToolTip(tr("The height of a capital letter of this annotation, in the "
                               "model's own size."));
    form->addRow(tr("Text height"), _textHeight);
    _autoPlace = new QCheckBox(tr("Automatic position"), this);
    _autoPlace->setObjectName(QStringLiteral("autoPlace"));
    _autoPlace->setToolTip(tr("Placed from what it is on, clear of the other annotations. "
                              "Switched off once you move it; switch it on to have it placed "
                              "again."));
    form->addRow(QString(), _autoPlace);

    fill();

    auto changed = [this]() { apply(); };
    for (auto box : {_upper, _lower, _textHeight}) {
        if (box) {
            connect(box, qOverload<double>(&QDoubleSpinBox::valueChanged), this, changed);
        }
    }
    if (_decimals) {
        connect(_decimals, qOverload<int>(&QSpinBox::valueChanged), this, changed);
    }
    if (_text) {
        connect(_text, &QPlainTextEdit::textChanged, this, changed);
    }
    connect(_autoPlace, &QCheckBox::toggled, this, changed);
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

void TaskCallout::apply()
{
    auto obj = object();
    if (_filling || !obj) {
        return;
    }
    // Only what differs is written: a property set to what it has would
    // still count as changed
    bool any = false;
    if (auto dim = freecad_cast<PMI::Dimension*>(obj)) {
        if (differs(dim->Upper.getValue(), _upper->value())) {
            dim->Upper.setValue(_upper->value());
            any = true;
        }
        if (differs(dim->Lower.getValue(), _lower->value())) {
            dim->Lower.setValue(_lower->value());
            any = true;
        }
        if (dim->DecimalPlaces.getValue() != _decimals->value()) {
            dim->DecimalPlaces.setValue(_decimals->value());
            any = true;
        }
    }
    if (auto note = freecad_cast<PMI::Note*>(obj)) {
        std::vector<std::string> text;
        for (auto& line : _text->toPlainText().split(QLatin1Char('\n'))) {
            text.emplace_back(line.toUtf8().constData());
        }
        if (text != note->Text.getValues()) {
            note->Text.setValues(text);
            any = true;
        }
    }
    if (differs(obj->TextHeight.getValue(), _textHeight->value())) {
        obj->TextHeight.setValue(_textHeight->value());
        any = true;
    }
    if (obj->AutoPlace.getValue() != _autoPlace->isChecked()) {
        obj->AutoPlace.setValue(_autoPlace->isChecked());
        any = true;
    }
    if (any) {
        // With what is stacked on it, which follows its size
        obj->recomputeFeature(true);
    }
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
