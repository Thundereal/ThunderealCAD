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

#include <QCoreApplication>
#include <QEvent>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QLabel>
#include <QVBoxLayout>

#include <Gui/PrefWidgets.h>
#include <Mod/PMI/Gui/PMIGuiParams.h>

#include "DlgSettingsPMI.h"

using namespace PMIGui;

DlgSettingsPMI::DlgSettingsPMI(QWidget* parent)
    : PreferencePage(parent)
{
    setWindowTitle(tr("PMI"));
    auto layout = new QVBoxLayout(this);
    auto size = new QGroupBox(this);
    size->setObjectName(QStringLiteral("textSize"));
    auto sizeRow = new QHBoxLayout(size);
    auto sizeLabel = new QLabel(size);
    sizeLabel->setObjectName(QStringLiteral("divisorLabel"));
    sizeRow->addWidget(sizeLabel);
    _divisor = new Gui::PrefSpinBox(size);
    _divisor->setObjectName(QStringLiteral("TextHeightDivisor"));
    _divisor->setEntryName("TextHeightDivisor");
    _divisor->setParamGrpPath("Mod/PMI");
    _divisor->setRange(5, 1000);
    _divisor->setSingleStep(5);
    _divisor->setValue(static_cast<int>(PMIGuiParams::defaultTextHeightDivisor()));
    sizeLabel->setBuddy(_divisor);
    sizeRow->addWidget(_divisor);
    sizeRow->addStretch();
    layout->addWidget(size);
    auto group = new QGroupBox(this);
    group->setObjectName(QStringLiteral("views"));
    auto inner = new QVBoxLayout(group);
    _newView = new Gui::PrefCheckBox(group);
    _newView->setObjectName(QStringLiteral("DoubleClickNewView"));
    _newView->setEntryName("DoubleClickNewView");
    _newView->setParamGrpPath("Mod/PMI");
    _newView->setChecked(false);
    inner->addWidget(_newView);
    layout->addWidget(group);

    // Read by Import::WriterStep, with the same default
    auto step = new QGroupBox(this);
    step->setObjectName(QStringLiteral("step"));
    auto row = new QHBoxLayout(step);
    auto label = new QLabel(step);
    label->setObjectName(QStringLiteral("exportColorLabel"));
    row->addWidget(label);
    _exportColor = new Gui::PrefColorButton(step);
    _exportColor->setObjectName(QStringLiteral("ExportColor"));
    _exportColor->setEntryName("ExportColor");
    _exportColor->setParamGrpPath("Mod/PMI");
    _exportColor->setColor(QColor(26, 64, 153));
    row->addWidget(_exportColor);
    row->addStretch();
    layout->addWidget(step);
    layout->addStretch();
    retranslateUi();
}

DlgSettingsPMI::~DlgSettingsPMI() = default;

void DlgSettingsPMI::retranslateUi()
{
    setWindowTitle(tr("PMI"));
    if (auto group = findChild<QGroupBox*>(QStringLiteral("textSize"))) {
        group->setTitle(tr("Text size"));
    }
    if (auto label = findChild<QLabel*>(QStringLiteral("divisorLabel"))) {
        label->setText(tr("Text height of a part's first annotation: part size divided by"));
    }
    _divisor->setToolTip(QCoreApplication::translate("PMIGuiParams",
                                                     PMIGuiParams::docTextHeightDivisor()));
    if (auto group = findChild<QGroupBox*>(QStringLiteral("views"))) {
        group->setTitle(tr("PMI views"));
    }
    _newView->setText(tr("Double-click opens a PMI view in a new 3D view"));
    _newView->setToolTip(
        tr("Double-clicking a PMI view in the tree makes it active in a new 3D view of the "
           "document, placed beside the others, rather than in the active one; a view "
           "already active in one brings that one up. Each 3D view shows a PMI view of its "
           "own."));
    if (auto group = findChild<QGroupBox*>(QStringLiteral("step"))) {
        group->setTitle(tr("STEP export"));
    }
    if (auto label = findChild<QLabel*>(QStringLiteral("exportColorLabel"))) {
        label->setText(tr("PMI graphics written in"));
    }
    _exportColor->setToolTip(
        tr("The colour of the annotations' graphics in a STEP file written with PMI (AP242): "
           "what another program draws them in. The 3D view's own colour is the default."));
}

void DlgSettingsPMI::saveSettings()
{
    _divisor->onSave();
    _newView->onSave();
    _exportColor->onSave();
}

void DlgSettingsPMI::loadSettings()
{
    _divisor->onRestore();
    _newView->onRestore();
    _exportColor->onRestore();
}

void DlgSettingsPMI::changeEvent(QEvent* event)
{
    if (event->type() == QEvent::LanguageChange) {
        retranslateUi();
    }
    QWidget::changeEvent(event);
}

#include "moc_DlgSettingsPMI.cpp"
