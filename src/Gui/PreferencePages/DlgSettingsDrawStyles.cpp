/****************************************************************************
 *   Copyright (c) 2020 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#include <boost/algorithm/string/predicate.hpp>
#include <App/MaterialAppearance.h>
#include <App/PropertyFile.h>
#include <Gui/Document.h>
#include <Gui/View3DInventor.h>
#include <Gui/Application.h>
#include "SyncViewProperty.h"

/*[[[cog
import DlgSettingsDrawStyles
DlgSettingsDrawStyles.define_begin()
]]]*/

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
#ifndef _PreComp_
#   include <QApplication>
#   include <QLabel>
#   include <QGroupBox>
#   include <QGridLayout>
#   include <QVBoxLayout>
#   include <QHBoxLayout>
#endif
#include <Gui/ViewParams.h>
// Auto generated code (Tools/params_utils.py:preference_dialog_define)
#include <Gui/Widgets.h>
#include "Gui/PreferencePages/DlgSettingsDrawStyles.h"
using namespace Gui::Dialog;
/* TRANSLATOR Gui::Dialog::DlgSettingsDrawStyles */

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
DlgSettingsDrawStyles::DlgSettingsDrawStyles(QWidget* parent)
    : PreferencePage( parent )
{

    QHBoxLayout *layoutRow = nullptr;
    auto layout = new QVBoxLayout(this);


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupGeneral = new QGroupBox(this);
    layout->addWidget(groupGeneral);
    auto layoutHorizGeneral = new QHBoxLayout(groupGeneral);
    auto layoutGeneral = new QVBoxLayout();
    layoutHorizGeneral->addLayout(layoutGeneral);
    layoutHorizGeneral->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    labelDefaultDrawStyle = new QLabel(this);
    layoutRow->addWidget(labelDefaultDrawStyle);
    DefaultDrawStyle = new Gui::PrefComboBox(this);
    layoutRow->addWidget(DefaultDrawStyle);
    DefaultDrawStyle->setEntryName("DefaultDrawStyle");
    DefaultDrawStyle->setParamGrpPath("View");
    for (int i=0; i<8; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        DefaultDrawStyle->addItem(QString());
    DefaultDrawStyle->setCurrentIndex(Gui::ViewParams::defaultDefaultDrawStyle());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    ForceSolidSingleSideLighting = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(ForceSolidSingleSideLighting);
    ForceSolidSingleSideLighting->setChecked(Gui::ViewParams::defaultForceSolidSingleSideLighting());
    ForceSolidSingleSideLighting->setEntryName("ForceSolidSingleSideLighting");
    ForceSolidSingleSideLighting->setParamGrpPath("View");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupSelection = new QGroupBox(this);
    layout->addWidget(groupSelection);
    auto layoutHorizSelection = new QHBoxLayout(groupSelection);
    auto layoutSelection = new QVBoxLayout();
    layoutHorizSelection->addLayout(layoutSelection);
    layoutHorizSelection->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelTransparencyOnTop = new QLabel(this);
    layoutRow->addWidget(labelTransparencyOnTop);
    TransparencyOnTop = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(TransparencyOnTop);
    TransparencyOnTop->setRange(-1e9, 1e9);
    TransparencyOnTop->setValue(Gui::ViewParams::defaultTransparencyOnTop());
    TransparencyOnTop->setEntryName("TransparencyOnTop");
    TransparencyOnTop->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionLineThicken = new QLabel(this);
    layoutRow->addWidget(labelSelectionLineThicken);
    SelectionLineThicken = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SelectionLineThicken);
    SelectionLineThicken->setRange(-1e9, 1e9);
    SelectionLineThicken->setValue(Gui::ViewParams::defaultSelectionLineThicken());
    SelectionLineThicken->setEntryName("SelectionLineThicken");
    SelectionLineThicken->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionLineMaxWidth = new QLabel(this);
    layoutRow->addWidget(labelSelectionLineMaxWidth);
    SelectionLineMaxWidth = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SelectionLineMaxWidth);
    SelectionLineMaxWidth->setRange(-1e9, 1e9);
    SelectionLineMaxWidth->setValue(Gui::ViewParams::defaultSelectionLineMaxWidth());
    SelectionLineMaxWidth->setEntryName("SelectionLineMaxWidth");
    SelectionLineMaxWidth->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionPointScale = new QLabel(this);
    layoutRow->addWidget(labelSelectionPointScale);
    SelectionPointScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SelectionPointScale);
    SelectionPointScale->setRange(-1e9, 1e9);
    SelectionPointScale->setValue(Gui::ViewParams::defaultSelectionPointScale());
    SelectionPointScale->setEntryName("SelectionPointScale");
    SelectionPointScale->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionPointMaxSize = new QLabel(this);
    layoutRow->addWidget(labelSelectionPointMaxSize);
    SelectionPointMaxSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SelectionPointMaxSize);
    SelectionPointMaxSize->setRange(-1e9, 1e9);
    SelectionPointMaxSize->setValue(Gui::ViewParams::defaultSelectionPointMaxSize());
    SelectionPointMaxSize->setEntryName("SelectionPointMaxSize");
    SelectionPointMaxSize->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionLinePattern = new QLabel(this);
    layoutRow->addWidget(labelSelectionLinePattern);
    SelectionLinePattern = new Gui::PrefLinePattern(this);
    layoutRow->addWidget(SelectionLinePattern);
    SelectionLinePattern->setEntryName("SelectionLinePattern");
    SelectionLinePattern->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    for (int i=1; i<SelectionLinePattern->count(); ++i) {
        if (SelectionLinePattern->itemData(i).toInt() == 0)
            SelectionLinePattern->setCurrentIndex(i);
    }

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionLinePatternScale = new QLabel(this);
    layoutRow->addWidget(labelSelectionLinePatternScale);
    SelectionLinePatternScale = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(SelectionLinePatternScale);
    SelectionLinePatternScale->setRange(-2147483647, 2147483647);
    SelectionLinePatternScale->setValue(Gui::ViewParams::defaultSelectionLinePatternScale());
    SelectionLinePatternScale->setEntryName("SelectionLinePatternScale");
    SelectionLinePatternScale->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelSelectionHiddenLineWidth = new QLabel(this);
    layoutRow->addWidget(labelSelectionHiddenLineWidth);
    SelectionHiddenLineWidth = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SelectionHiddenLineWidth);
    SelectionHiddenLineWidth->setRange(-1e9, 1e9);
    SelectionHiddenLineWidth->setValue(Gui::ViewParams::defaultSelectionHiddenLineWidth());
    SelectionHiddenLineWidth->setEntryName("SelectionHiddenLineWidth");
    SelectionHiddenLineWidth->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutSelection->addLayout(layoutRow);
    labelOutlineThicken = new QLabel(this);
    layoutRow->addWidget(labelOutlineThicken);
    OutlineThicken = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(OutlineThicken);
    OutlineThicken->setRange(-1e9, 1e9);
    OutlineThicken->setValue(Gui::ViewParams::defaultOutlineThicken());
    OutlineThicken->setEntryName("OutlineThicken");
    OutlineThicken->setParamGrpPath("View");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupDatums = new QGroupBox(this);
    layout->addWidget(groupDatums);
    auto layoutHorizDatums = new QHBoxLayout(groupDatums);
    auto layoutDatums = new QVBoxLayout();
    layoutHorizDatums->addLayout(layoutDatums);
    layoutHorizDatums->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    DatumScreenSize = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(DatumScreenSize);
    DatumScreenSize->setChecked(Gui::ViewParams::defaultDatumScreenSize());
    DatumScreenSize->setEntryName("DatumScreenSize");
    DatumScreenSize->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    labelDatumScale = new QLabel(this);
    layoutRow->addWidget(labelDatumScale);
    DatumScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(DatumScale);
    DatumScale->setValue(Gui::ViewParams::defaultDatumScale());
    DatumScale->setEntryName("DatumScale");
    DatumScale->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    DatumScale->setMinimum(1.0);
    DatumScale->setMaximum(1000.0);
    DatumScale->setSingleStep(10.0);
    DatumScale->setValue(Gui::ViewParams::defaultDatumScale());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    labelDatumPlaneSize = new QLabel(this);
    layoutRow->addWidget(labelDatumPlaneSize);
    DatumPlaneSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(DatumPlaneSize);
    DatumPlaneSize->setValue(Gui::ViewParams::defaultDatumPlaneSize());
    DatumPlaneSize->setEntryName("DatumPlaneSize");
    DatumPlaneSize->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    DatumPlaneSize->setMinimum(1.0);
    DatumPlaneSize->setMaximum(1000.0);
    DatumPlaneSize->setSingleStep(1.0);
    DatumPlaneSize->setValue(Gui::ViewParams::defaultDatumPlaneSize());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    labelDatumLineSize = new QLabel(this);
    layoutRow->addWidget(labelDatumLineSize);
    DatumLineSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(DatumLineSize);
    DatumLineSize->setValue(Gui::ViewParams::defaultDatumLineSize());
    DatumLineSize->setEntryName("DatumLineSize");
    DatumLineSize->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    DatumLineSize->setMinimum(1.0);
    DatumLineSize->setMaximum(1000.0);
    DatumLineSize->setSingleStep(1.0);
    DatumLineSize->setValue(Gui::ViewParams::defaultDatumLineSize());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    labelDatumTemporaryScaleFactor = new QLabel(this);
    layoutRow->addWidget(labelDatumTemporaryScaleFactor);
    DatumTemporaryScaleFactor = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(DatumTemporaryScaleFactor);
    DatumTemporaryScaleFactor->setValue(Gui::ViewParams::defaultDatumTemporaryScaleFactor());
    DatumTemporaryScaleFactor->setEntryName("DatumTemporaryScaleFactor");
    DatumTemporaryScaleFactor->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    DatumTemporaryScaleFactor->setMinimum(1.0);
    DatumTemporaryScaleFactor->setMaximum(10.0);
    DatumTemporaryScaleFactor->setSingleStep(0.5);
    DatumTemporaryScaleFactor->setDecimals(1);
    DatumTemporaryScaleFactor->setValue(Gui::ViewParams::defaultDatumTemporaryScaleFactor());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutDatums->addLayout(layoutRow);
    DatumShowThrough = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(DatumShowThrough);
    DatumShowThrough->setChecked(Gui::ViewParams::defaultDatumShowThrough());
    DatumShowThrough->setEntryName("DatumShowThrough");
    DatumShowThrough->setParamGrpPath("View");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupHiddenLines = new QGroupBox(this);
    layout->addWidget(groupHiddenLines);
    auto layoutHorizHiddenLines = new QHBoxLayout(groupHiddenLines);
    auto layoutHiddenLines = new QVBoxLayout();
    layoutHorizHiddenLines->addLayout(layoutHiddenLines);
    layoutHorizHiddenLines->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    labelHiddenLineSync = new QLabel(this);
    layoutRow->addWidget(labelHiddenLineSync);
    HiddenLineSync = new Gui::PrefComboBox(this);
    layoutRow->addWidget(HiddenLineSync);
    HiddenLineSync->setEntryName("HiddenLineSync");
    HiddenLineSync->setParamGrpPath("View");
    for (int i=0; i<4; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        HiddenLineSync->addItem(QString());
    HiddenLineSync->setCurrentIndex(Gui::ViewParams::defaultHiddenLineSync());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineFaceColor = new Gui::PrefColorButton(this);
    layoutRow->addWidget(HiddenLineFaceColor);
    HiddenLineFaceColor->setPackedColor(Gui::ViewParams::defaultHiddenLineFaceColor());
    HiddenLineFaceColor->setEntryName("HiddenLineFaceColor");
    HiddenLineFaceColor->setParamGrpPath("View");
    HiddenLineOverrideFaceColor = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineOverrideFaceColor);
    HiddenLineOverrideFaceColor->setChecked(Gui::ViewParams::defaultHiddenLineOverrideFaceColor());
    HiddenLineOverrideFaceColor->setEntryName("HiddenLineOverrideFaceColor");
    HiddenLineOverrideFaceColor->setParamGrpPath("View");
    HiddenLineFaceColor->setEnabled(HiddenLineOverrideFaceColor->isChecked());
    connect(HiddenLineOverrideFaceColor, SIGNAL(toggled(bool)), HiddenLineFaceColor, SLOT(setEnabled(bool)));
    HiddenLineFaceColor->setAllowTransparency(true);

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineColor = new Gui::PrefColorButton(this);
    layoutRow->addWidget(HiddenLineColor);
    HiddenLineColor->setPackedColor(Gui::ViewParams::defaultHiddenLineColor());
    HiddenLineColor->setEntryName("HiddenLineColor");
    HiddenLineColor->setParamGrpPath("View");
    HiddenLineOverrideColor = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineOverrideColor);
    HiddenLineOverrideColor->setChecked(Gui::ViewParams::defaultHiddenLineOverrideColor());
    HiddenLineOverrideColor->setEntryName("HiddenLineOverrideColor");
    HiddenLineOverrideColor->setParamGrpPath("View");
    HiddenLineColor->setEnabled(HiddenLineOverrideColor->isChecked());
    connect(HiddenLineOverrideColor, SIGNAL(toggled(bool)), HiddenLineColor, SLOT(setEnabled(bool)));
    HiddenLineColor->setAllowTransparency(true);

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineBackground = new Gui::PrefColorButton(this);
    layoutRow->addWidget(HiddenLineBackground);
    HiddenLineBackground->setPackedColor(Gui::ViewParams::defaultHiddenLineBackground());
    HiddenLineBackground->setEntryName("HiddenLineBackground");
    HiddenLineBackground->setParamGrpPath("View");
    HiddenLineOverrideBackground = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineOverrideBackground);
    HiddenLineOverrideBackground->setChecked(Gui::ViewParams::defaultHiddenLineOverrideBackground());
    HiddenLineOverrideBackground->setEntryName("HiddenLineOverrideBackground");
    HiddenLineOverrideBackground->setParamGrpPath("View");
    HiddenLineBackground->setEnabled(HiddenLineOverrideBackground->isChecked());
    connect(HiddenLineOverrideBackground, SIGNAL(toggled(bool)), HiddenLineBackground, SLOT(setEnabled(bool)));
    HiddenLineBackground->setAllowTransparency(true);

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineShaded = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineShaded);
    HiddenLineShaded->setChecked(Gui::ViewParams::defaultHiddenLineShaded());
    HiddenLineShaded->setEntryName("HiddenLineShaded");
    HiddenLineShaded->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineShowOutline = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineShowOutline);
    HiddenLineShowOutline->setChecked(Gui::ViewParams::defaultHiddenLineShowOutline());
    HiddenLineShowOutline->setEntryName("HiddenLineShowOutline");
    HiddenLineShowOutline->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLinePerFaceOutline = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLinePerFaceOutline);
    HiddenLinePerFaceOutline->setChecked(Gui::ViewParams::defaultHiddenLinePerFaceOutline());
    HiddenLinePerFaceOutline->setEntryName("HiddenLinePerFaceOutline");
    HiddenLinePerFaceOutline->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineSceneOutline = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineSceneOutline);
    HiddenLineSceneOutline->setChecked(Gui::ViewParams::defaultHiddenLineSceneOutline());
    HiddenLineSceneOutline->setEntryName("HiddenLineSceneOutline");
    HiddenLineSceneOutline->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    labelHiddenLineOutlineWidth = new QLabel(this);
    layoutRow->addWidget(labelHiddenLineOutlineWidth);
    HiddenLineOutlineWidth = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(HiddenLineOutlineWidth);
    HiddenLineOutlineWidth->setValue(Gui::ViewParams::defaultHiddenLineOutlineWidth());
    HiddenLineOutlineWidth->setEntryName("HiddenLineOutlineWidth");
    HiddenLineOutlineWidth->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    HiddenLineOutlineWidth->setMinimum(0.0);
    HiddenLineOutlineWidth->setMaximum(100.0);
    HiddenLineOutlineWidth->setSingleStep(0.5);
    HiddenLineOutlineWidth->setValue(Gui::ViewParams::defaultHiddenLineOutlineWidth());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineHideFace = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineHideFace);
    HiddenLineHideFace->setChecked(Gui::ViewParams::defaultHiddenLineHideFace());
    HiddenLineHideFace->setEntryName("HiddenLineHideFace");
    HiddenLineHideFace->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineHideSeam = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineHideSeam);
    HiddenLineHideSeam->setChecked(Gui::ViewParams::defaultHiddenLineHideSeam());
    HiddenLineHideSeam->setEntryName("HiddenLineHideSeam");
    HiddenLineHideSeam->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineHideVertex = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineHideVertex);
    HiddenLineHideVertex->setChecked(Gui::ViewParams::defaultHiddenLineHideVertex());
    HiddenLineHideVertex->setEntryName("HiddenLineHideVertex");
    HiddenLineHideVertex->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    HiddenLineTransparency = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(HiddenLineTransparency);
    HiddenLineTransparency->setValue(Gui::ViewParams::defaultHiddenLineTransparency());
    HiddenLineTransparency->setEntryName("HiddenLineTransparency");
    HiddenLineTransparency->setParamGrpPath("View");
    HiddenLineOverrideTransparency = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(HiddenLineOverrideTransparency);
    HiddenLineOverrideTransparency->setChecked(Gui::ViewParams::defaultHiddenLineOverrideTransparency());
    HiddenLineOverrideTransparency->setEntryName("HiddenLineOverrideTransparency");
    HiddenLineOverrideTransparency->setParamGrpPath("View");
    HiddenLineTransparency->setEnabled(HiddenLineOverrideTransparency->isChecked());
    connect(HiddenLineOverrideTransparency, SIGNAL(toggled(bool)), HiddenLineTransparency, SLOT(setEnabled(bool)));

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    labelHiddenLineWidth = new QLabel(this);
    layoutRow->addWidget(labelHiddenLineWidth);
    HiddenLineWidth = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(HiddenLineWidth);
    HiddenLineWidth->setRange(-1e9, 1e9);
    HiddenLineWidth->setValue(Gui::ViewParams::defaultHiddenLineWidth());
    HiddenLineWidth->setEntryName("HiddenLineWidth");
    HiddenLineWidth->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutHiddenLines->addLayout(layoutRow);
    labelHiddenLinePointSize = new QLabel(this);
    layoutRow->addWidget(labelHiddenLinePointSize);
    HiddenLinePointSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(HiddenLinePointSize);
    HiddenLinePointSize->setRange(-1e9, 1e9);
    HiddenLinePointSize->setValue(Gui::ViewParams::defaultHiddenLinePointSize());
    HiddenLinePointSize->setEntryName("HiddenLinePointSize");
    HiddenLinePointSize->setParamGrpPath("View");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupShadow = new QGroupBox(this);
    layout->addWidget(groupShadow);
    auto layoutHorizShadow = new QHBoxLayout(groupShadow);
    auto layoutShadow = new QVBoxLayout();
    layoutHorizShadow->addLayout(layoutShadow);
    layoutHorizShadow->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowSync = new QLabel(this);
    layoutRow->addWidget(labelShadowSync);
    ShadowSync = new Gui::PrefComboBox(this);
    layoutRow->addWidget(ShadowSync);
    ShadowSync->setEntryName("ShadowSync");
    ShadowSync->setParamGrpPath("View");
    for (int i=0; i<4; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        ShadowSync->addItem(QString());
    ShadowSync->setCurrentIndex(Gui::ViewParams::defaultShadowSync());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    ShadowShowGround = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(ShadowShowGround);
    ShadowShowGround->setChecked(Gui::ViewParams::defaultShadowShowGround());
    ShadowShowGround->setEntryName("ShadowShowGround");
    ShadowShowGround->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    ShadowGroundBackFaceCull = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(ShadowGroundBackFaceCull);
    ShadowGroundBackFaceCull->setChecked(Gui::ViewParams::defaultShadowGroundBackFaceCull());
    ShadowGroundBackFaceCull->setEntryName("ShadowGroundBackFaceCull");
    ShadowGroundBackFaceCull->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundColor = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundColor);
    ShadowGroundColor = new Gui::PrefColorButton(this);
    layoutRow->addWidget(ShadowGroundColor);
    ShadowGroundColor->setPackedColor(Gui::ViewParams::defaultShadowGroundColor());
    ShadowGroundColor->setEntryName("ShadowGroundColor");
    ShadowGroundColor->setParamGrpPath("View");
    ShadowGroundColor->setAllowTransparency(true);

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundScale = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundScale);
    ShadowGroundScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowGroundScale);
    ShadowGroundScale->setValue(Gui::ViewParams::defaultShadowGroundScale());
    ShadowGroundScale->setEntryName("ShadowGroundScale");
    ShadowGroundScale->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowGroundScale->setMinimum(0.0);
    ShadowGroundScale->setMaximum(10000000.0);
    ShadowGroundScale->setSingleStep(0.5);
    ShadowGroundScale->setValue(Gui::ViewParams::defaultShadowGroundScale());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundTransparency = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundTransparency);
    ShadowGroundTransparency = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowGroundTransparency);
    ShadowGroundTransparency->setValue(Gui::ViewParams::defaultShadowGroundTransparency());
    ShadowGroundTransparency->setEntryName("ShadowGroundTransparency");
    ShadowGroundTransparency->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowGroundTransparency->setMinimum(0.0);
    ShadowGroundTransparency->setMaximum(1.0);
    ShadowGroundTransparency->setSingleStep(0.1);
    ShadowGroundTransparency->setValue(Gui::ViewParams::defaultShadowGroundTransparency());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundTexture = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundTexture);
    ShadowGroundTexture = new Gui::PrefFileChooser(this);
    layoutRow->addWidget(ShadowGroundTexture);
    ShadowGroundTexture->setFileNameStd(Gui::ViewParams::defaultShadowGroundTexture());
    ShadowGroundTexture->setEntryName("ShadowGroundTexture");
    ShadowGroundTexture->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundTextureSize = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundTextureSize);
    ShadowGroundTextureSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowGroundTextureSize);
    ShadowGroundTextureSize->setValue(Gui::ViewParams::defaultShadowGroundTextureSize());
    ShadowGroundTextureSize->setEntryName("ShadowGroundTextureSize");
    ShadowGroundTextureSize->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowGroundTextureSize->setMinimum(0.0);
    ShadowGroundTextureSize->setMaximum(10000000.0);
    ShadowGroundTextureSize->setSingleStep(10.0);
    ShadowGroundTextureSize->setValue(Gui::ViewParams::defaultShadowGroundTextureSize());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowGroundBumpMap = new QLabel(this);
    layoutRow->addWidget(labelShadowGroundBumpMap);
    ShadowGroundBumpMap = new Gui::PrefFileChooser(this);
    layoutRow->addWidget(ShadowGroundBumpMap);
    ShadowGroundBumpMap->setFileNameStd(Gui::ViewParams::defaultShadowGroundBumpMap());
    ShadowGroundBumpMap->setEntryName("ShadowGroundBumpMap");
    ShadowGroundBumpMap->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    ShadowGroundShading = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(ShadowGroundShading);
    ShadowGroundShading->setChecked(Gui::ViewParams::defaultShadowGroundShading());
    ShadowGroundShading->setEntryName("ShadowGroundShading");
    ShadowGroundShading->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowPrecision = new QLabel(this);
    layoutRow->addWidget(labelShadowPrecision);
    ShadowPrecision = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowPrecision);
    ShadowPrecision->setValue(Gui::ViewParams::defaultShadowPrecision());
    ShadowPrecision->setEntryName("ShadowPrecision");
    ShadowPrecision->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowPrecision->setMinimum(0.0);
    ShadowPrecision->setMaximum(1.0);
    ShadowPrecision->setSingleStep(0.1);
    ShadowPrecision->setValue(Gui::ViewParams::defaultShadowPrecision());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowSmoothBorder = new QLabel(this);
    layoutRow->addWidget(labelShadowSmoothBorder);
    ShadowSmoothBorder = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(ShadowSmoothBorder);
    ShadowSmoothBorder->setRange(-2147483647, 2147483647);
    ShadowSmoothBorder->setValue(Gui::ViewParams::defaultShadowSmoothBorder());
    ShadowSmoothBorder->setEntryName("ShadowSmoothBorder");
    ShadowSmoothBorder->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowSpreadSize = new QLabel(this);
    layoutRow->addWidget(labelShadowSpreadSize);
    ShadowSpreadSize = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(ShadowSpreadSize);
    ShadowSpreadSize->setValue(Gui::ViewParams::defaultShadowSpreadSize());
    ShadowSpreadSize->setEntryName("ShadowSpreadSize");
    ShadowSpreadSize->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowSpreadSize->setMinimum(0);
    ShadowSpreadSize->setMaximum(10000000.0);
    ShadowSpreadSize->setSingleStep(500);
    ShadowSpreadSize->setValue(Gui::ViewParams::defaultShadowSpreadSize());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowSpreadSampleSize = new QLabel(this);
    layoutRow->addWidget(labelShadowSpreadSampleSize);
    ShadowSpreadSampleSize = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(ShadowSpreadSampleSize);
    ShadowSpreadSampleSize->setRange(-2147483647, 2147483647);
    ShadowSpreadSampleSize->setValue(Gui::ViewParams::defaultShadowSpreadSampleSize());
    ShadowSpreadSampleSize->setEntryName("ShadowSpreadSampleSize");
    ShadowSpreadSampleSize->setParamGrpPath("View");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowEpsilon = new QLabel(this);
    layoutRow->addWidget(labelShadowEpsilon);
    ShadowEpsilon = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowEpsilon);
    ShadowEpsilon->setValue(Gui::ViewParams::defaultShadowEpsilon());
    ShadowEpsilon->setEntryName("ShadowEpsilon");
    ShadowEpsilon->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowEpsilon->setMinimum(0.0);
    ShadowEpsilon->setMaximum(1.0);
    ShadowEpsilon->setSingleStep(1e-05);
    ShadowEpsilon->setDecimals(10);
    ShadowEpsilon->setValue(Gui::ViewParams::defaultShadowEpsilon());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutShadow->addLayout(layoutRow);
    labelShadowThreshold = new QLabel(this);
    layoutRow->addWidget(labelShadowThreshold);
    ShadowThreshold = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(ShadowThreshold);
    ShadowThreshold->setValue(Gui::ViewParams::defaultShadowThreshold());
    ShadowThreshold->setEntryName("ShadowThreshold");
    ShadowThreshold->setParamGrpPath("View");
    // Auto generated code (Tools/params_utils.py:init_widget)
    ShadowThreshold->setMinimum(0.0);
    ShadowThreshold->setMaximum(1.0);
    ShadowThreshold->setSingleStep(0.1);
    ShadowThreshold->setValue(Gui::ViewParams::defaultShadowThreshold());
    layout->addItem(new QSpacerItem(40, 20, QSizePolicy::Fixed, QSizePolicy::Expanding));
    retranslateUi();
    // Auto generated code (Tools/params_utils.py:preference_dialog_define)
    snapshot();
    Active = true;
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
DlgSettingsDrawStyles::~DlgSettingsDrawStyles()
{
    Active = false;
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsDrawStyles::saveSettings()
{
    // Auto generated code (Tools/params_utils.py:widgets_save)
    DefaultDrawStyle->onSave();
    ForceSolidSingleSideLighting->onSave();
    TransparencyOnTop->onSave();
    SelectionLineThicken->onSave();
    SelectionLineMaxWidth->onSave();
    SelectionPointScale->onSave();
    SelectionPointMaxSize->onSave();
    SelectionLinePattern->onSave();
    SelectionLinePatternScale->onSave();
    SelectionHiddenLineWidth->onSave();
    OutlineThicken->onSave();
    DatumScreenSize->onSave();
    DatumScale->onSave();
    DatumPlaneSize->onSave();
    DatumLineSize->onSave();
    DatumTemporaryScaleFactor->onSave();
    DatumShowThrough->onSave();
    HiddenLineSync->onSave();
    HiddenLineFaceColor->onSave();
    HiddenLineOverrideFaceColor->onSave();
    HiddenLineColor->onSave();
    HiddenLineOverrideColor->onSave();
    HiddenLineBackground->onSave();
    HiddenLineOverrideBackground->onSave();
    HiddenLineShaded->onSave();
    HiddenLineShowOutline->onSave();
    HiddenLinePerFaceOutline->onSave();
    HiddenLineSceneOutline->onSave();
    HiddenLineOutlineWidth->onSave();
    HiddenLineHideFace->onSave();
    HiddenLineHideSeam->onSave();
    HiddenLineHideVertex->onSave();
    HiddenLineTransparency->onSave();
    HiddenLineOverrideTransparency->onSave();
    HiddenLineWidth->onSave();
    HiddenLinePointSize->onSave();
    ShadowSync->onSave();
    ShadowShowGround->onSave();
    ShadowGroundBackFaceCull->onSave();
    ShadowGroundColor->onSave();
    ShadowGroundScale->onSave();
    ShadowGroundTransparency->onSave();
    ShadowGroundTexture->onSave();
    ShadowGroundTextureSize->onSave();
    ShadowGroundBumpMap->onSave();
    ShadowGroundShading->onSave();
    ShadowPrecision->onSave();
    ShadowSmoothBorder->onSave();
    ShadowSpreadSize->onSave();
    ShadowSpreadSampleSize->onSave();
    ShadowEpsilon->onSave();
    ShadowThreshold->onSave();
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsDrawStyles::loadSettings()
{
    // Auto generated code (Tools/params_utils.py:widgets_restore)
    DefaultDrawStyle->onRestore();
    ForceSolidSingleSideLighting->onRestore();
    TransparencyOnTop->onRestore();
    SelectionLineThicken->onRestore();
    SelectionLineMaxWidth->onRestore();
    SelectionPointScale->onRestore();
    SelectionPointMaxSize->onRestore();
    SelectionLinePattern->onRestore();
    SelectionLinePatternScale->onRestore();
    SelectionHiddenLineWidth->onRestore();
    OutlineThicken->onRestore();
    DatumScreenSize->onRestore();
    DatumScale->onRestore();
    DatumPlaneSize->onRestore();
    DatumLineSize->onRestore();
    DatumTemporaryScaleFactor->onRestore();
    DatumShowThrough->onRestore();
    HiddenLineSync->onRestore();
    HiddenLineFaceColor->onRestore();
    HiddenLineOverrideFaceColor->onRestore();
    HiddenLineColor->onRestore();
    HiddenLineOverrideColor->onRestore();
    HiddenLineBackground->onRestore();
    HiddenLineOverrideBackground->onRestore();
    HiddenLineShaded->onRestore();
    HiddenLineShowOutline->onRestore();
    HiddenLinePerFaceOutline->onRestore();
    HiddenLineSceneOutline->onRestore();
    HiddenLineOutlineWidth->onRestore();
    HiddenLineHideFace->onRestore();
    HiddenLineHideSeam->onRestore();
    HiddenLineHideVertex->onRestore();
    HiddenLineTransparency->onRestore();
    HiddenLineOverrideTransparency->onRestore();
    HiddenLineWidth->onRestore();
    HiddenLinePointSize->onRestore();
    ShadowSync->onRestore();
    ShadowShowGround->onRestore();
    ShadowGroundBackFaceCull->onRestore();
    ShadowGroundColor->onRestore();
    ShadowGroundScale->onRestore();
    ShadowGroundTransparency->onRestore();
    ShadowGroundTexture->onRestore();
    ShadowGroundTextureSize->onRestore();
    ShadowGroundBumpMap->onRestore();
    ShadowGroundShading->onRestore();
    ShadowPrecision->onRestore();
    ShadowSmoothBorder->onRestore();
    ShadowSpreadSize->onRestore();
    ShadowSpreadSampleSize->onRestore();
    ShadowEpsilon->onRestore();
    ShadowThreshold->onRestore();
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsDrawStyles::retranslateUi()
{
    setWindowTitle(QObject::tr("Display styles"));
    groupGeneral->setTitle(QObject::tr("General"));
    DefaultDrawStyle->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDefaultDrawStyle())));
    labelDefaultDrawStyle->setText(QObject::tr("Default display style"));
    labelDefaultDrawStyle->setToolTip(DefaultDrawStyle->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    DefaultDrawStyle->setItemText(0, QObject::tr("As Is"));
    DefaultDrawStyle->setItemData(0, QObject::tr("Display style, normal display mode"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(1, QObject::tr("Points"));
    DefaultDrawStyle->setItemData(1, QObject::tr("Display style, show points only"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(2, QObject::tr("Wireframe"));
    DefaultDrawStyle->setItemData(2, QObject::tr("Display style, show wire frame only"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(3, QObject::tr("Hidden Line"));
    DefaultDrawStyle->setItemData(3, QObject::tr("Display style, show hidden line by display object as transparent"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(4, QObject::tr("No Shading"));
    DefaultDrawStyle->setItemData(4, QObject::tr("Display style, shading forced off"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(5, QObject::tr("Shaded"));
    DefaultDrawStyle->setItemData(5, QObject::tr("Display style, shading force on"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(6, QObject::tr("Flat Lines"));
    DefaultDrawStyle->setItemData(6, QObject::tr("Display style, show both wire frame and face with shading"), Qt::ToolTipRole);
    DefaultDrawStyle->setItemText(7, QObject::tr("Tessellation"));
    DefaultDrawStyle->setItemData(7, QObject::tr("Display style, show tessellation wire frame"), Qt::ToolTipRole);
    ForceSolidSingleSideLighting->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docForceSolidSingleSideLighting())));
    ForceSolidSingleSideLighting->setText(QObject::tr("Force single side lighting on solid"));
    groupSelection->setTitle(QObject::tr("Selection"));
    TransparencyOnTop->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docTransparencyOnTop())));
    labelTransparencyOnTop->setText(QObject::tr("Transparency"));
    labelTransparencyOnTop->setToolTip(TransparencyOnTop->toolTip());
    SelectionLineThicken->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionLineThicken())));
    labelSelectionLineThicken->setText(QObject::tr("Line width multiplier"));
    labelSelectionLineThicken->setToolTip(SelectionLineThicken->toolTip());
    SelectionLineMaxWidth->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionLineMaxWidth())));
    labelSelectionLineMaxWidth->setText(QObject::tr("Maximum line width"));
    labelSelectionLineMaxWidth->setToolTip(SelectionLineMaxWidth->toolTip());
    SelectionPointScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionPointScale())));
    labelSelectionPointScale->setText(QObject::tr("Point size multiplier"));
    labelSelectionPointScale->setToolTip(SelectionPointScale->toolTip());
    SelectionPointMaxSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionPointMaxSize())));
    labelSelectionPointMaxSize->setText(QObject::tr("Maximum point size"));
    labelSelectionPointMaxSize->setToolTip(SelectionPointMaxSize->toolTip());
    SelectionLinePattern->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionLinePattern())));
    labelSelectionLinePattern->setText(QObject::tr("Selected hidden line pattern"));
    labelSelectionLinePattern->setToolTip(SelectionLinePattern->toolTip());
    SelectionLinePatternScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionLinePatternScale())));
    labelSelectionLinePatternScale->setText(QObject::tr("Selected line pattern scale"));
    labelSelectionLinePatternScale->setToolTip(SelectionLinePatternScale->toolTip());
    SelectionHiddenLineWidth->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docSelectionHiddenLineWidth())));
    labelSelectionHiddenLineWidth->setText(QObject::tr("Selected hidden line width"));
    labelSelectionHiddenLineWidth->setToolTip(SelectionHiddenLineWidth->toolTip());
    OutlineThicken->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docOutlineThicken())));
    labelOutlineThicken->setText(QObject::tr("Outline width multiplier"));
    labelOutlineThicken->setToolTip(OutlineThicken->toolTip());
    groupDatums->setTitle(QObject::tr("Datums"));
    DatumScreenSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumScreenSize())));
    DatumScreenSize->setText(QObject::tr("Constant datum size on screen"));
    DatumScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumScale())));
    labelDatumScale->setText(QObject::tr("Datum scale"));
    labelDatumScale->setToolTip(DatumScale->toolTip());
    DatumPlaneSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumPlaneSize())));
    labelDatumPlaneSize->setText(QObject::tr("Datum plane size"));
    labelDatumPlaneSize->setToolTip(DatumPlaneSize->toolTip());
    DatumLineSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumLineSize())));
    labelDatumLineSize->setText(QObject::tr("Datum line size"));
    labelDatumLineSize->setToolTip(DatumLineSize->toolTip());
    DatumTemporaryScaleFactor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumTemporaryScaleFactor())));
    labelDatumTemporaryScaleFactor->setText(QObject::tr("Datum temporary scale"));
    labelDatumTemporaryScaleFactor->setToolTip(DatumTemporaryScaleFactor->toolTip());
    DatumShowThrough->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docDatumShowThrough())));
    DatumShowThrough->setText(QObject::tr("PartDesign datums show through solids"));
    groupHiddenLines->setTitle(QObject::tr("Hidden Lines"));
    HiddenLineSync->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineSync())));
    labelHiddenLineSync->setText(QObject::tr("Synchronize"));
    labelHiddenLineSync->setToolTip(HiddenLineSync->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    HiddenLineSync->setItemText(0, QObject::tr("None"));
    HiddenLineSync->setItemData(0, QObject::tr("No change to opened document"), Qt::ToolTipRole);
    HiddenLineSync->setItemText(1, QObject::tr("Apply to active view"));
    HiddenLineSync->setItemData(1, QObject::tr("Auto apply changed setting to the current active view"), Qt::ToolTipRole);
    HiddenLineSync->setItemText(2, QObject::tr("Apply to active document"));
    HiddenLineSync->setItemData(2, QObject::tr("Auto apply changed setting to all views of the current active document"), Qt::ToolTipRole);
    HiddenLineSync->setItemText(3, QObject::tr("Apply to all open documents"));
    HiddenLineSync->setItemData(3, QObject::tr("Auto apply changed setting to all opened documents"), Qt::ToolTipRole);
    HiddenLineFaceColor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineFaceColor())));
    HiddenLineOverrideFaceColor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineOverrideFaceColor())));
    HiddenLineOverrideFaceColor->setText(QObject::tr("Override face color"));
    HiddenLineColor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineColor())));
    HiddenLineOverrideColor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineOverrideColor())));
    HiddenLineOverrideColor->setText(QObject::tr("Override line color"));
    HiddenLineBackground->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineBackground())));
    HiddenLineOverrideBackground->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineOverrideBackground())));
    HiddenLineOverrideBackground->setText(QObject::tr("Override background color"));
    HiddenLineShaded->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineShaded())));
    HiddenLineShaded->setText(QObject::tr("Shaded"));
    HiddenLineShowOutline->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineShowOutline())));
    HiddenLineShowOutline->setText(QObject::tr("Draw outline"));
    HiddenLinePerFaceOutline->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLinePerFaceOutline())));
    HiddenLinePerFaceOutline->setText(QObject::tr("Draw per face outline"));
    HiddenLineSceneOutline->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineSceneOutline())));
    HiddenLineSceneOutline->setText(QObject::tr("Draw scene outline"));
    HiddenLineOutlineWidth->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineOutlineWidth())));
    labelHiddenLineOutlineWidth->setText(QObject::tr("Outline width"));
    labelHiddenLineOutlineWidth->setToolTip(HiddenLineOutlineWidth->toolTip());
    HiddenLineHideFace->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineHideFace())));
    HiddenLineHideFace->setText(QObject::tr("Hide face"));
    HiddenLineHideSeam->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineHideSeam())));
    HiddenLineHideSeam->setText(QObject::tr("Hide seam edge"));
    HiddenLineHideVertex->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineHideVertex())));
    HiddenLineHideVertex->setText(QObject::tr("Hide vertex"));
    HiddenLineTransparency->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineTransparency())));
    HiddenLineOverrideTransparency->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineOverrideTransparency())));
    HiddenLineOverrideTransparency->setText(QObject::tr("Override transparency"));
    HiddenLineWidth->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLineWidth())));
    labelHiddenLineWidth->setText(QObject::tr("Line width"));
    labelHiddenLineWidth->setToolTip(HiddenLineWidth->toolTip());
    HiddenLinePointSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docHiddenLinePointSize())));
    labelHiddenLinePointSize->setText(QObject::tr("Point size"));
    labelHiddenLinePointSize->setToolTip(HiddenLinePointSize->toolTip());
    groupShadow->setTitle(QObject::tr("Shadow"));
    ShadowSync->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowSync())));
    labelShadowSync->setText(QObject::tr("Synchronize"));
    labelShadowSync->setToolTip(ShadowSync->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    ShadowSync->setItemText(0, QObject::tr("None"));
    ShadowSync->setItemData(0, QObject::tr("No change to opened document"), Qt::ToolTipRole);
    ShadowSync->setItemText(1, QObject::tr("Apply to active view"));
    ShadowSync->setItemData(1, QObject::tr("Auto apply changed setting to the current active view"), Qt::ToolTipRole);
    ShadowSync->setItemText(2, QObject::tr("Apply to active document"));
    ShadowSync->setItemData(2, QObject::tr("Auto apply changed setting to all views of the current active document"), Qt::ToolTipRole);
    ShadowSync->setItemText(3, QObject::tr("Apply to all open documents"));
    ShadowSync->setItemData(3, QObject::tr("Auto apply changed setting to all opened documents"), Qt::ToolTipRole);
    ShadowShowGround->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowShowGround())));
    ShadowShowGround->setText(QObject::tr("Show ground"));
    ShadowGroundBackFaceCull->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundBackFaceCull())));
    ShadowGroundBackFaceCull->setText(QObject::tr("Ground back face culling"));
    ShadowGroundColor->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundColor())));
    labelShadowGroundColor->setText(QObject::tr("Ground color"));
    labelShadowGroundColor->setToolTip(ShadowGroundColor->toolTip());
    ShadowGroundScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundScale())));
    labelShadowGroundScale->setText(QObject::tr("Ground scale"));
    labelShadowGroundScale->setToolTip(ShadowGroundScale->toolTip());
    ShadowGroundTransparency->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundTransparency())));
    labelShadowGroundTransparency->setText(QObject::tr("Ground transparency"));
    labelShadowGroundTransparency->setToolTip(ShadowGroundTransparency->toolTip());
    ShadowGroundTexture->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundTexture())));
    labelShadowGroundTexture->setText(QObject::tr("Ground texture"));
    labelShadowGroundTexture->setToolTip(ShadowGroundTexture->toolTip());
    ShadowGroundTextureSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundTextureSize())));
    labelShadowGroundTextureSize->setText(QObject::tr("Ground texture size"));
    labelShadowGroundTextureSize->setToolTip(ShadowGroundTextureSize->toolTip());
    ShadowGroundBumpMap->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundBumpMap())));
    labelShadowGroundBumpMap->setText(QObject::tr("Ground bump map"));
    labelShadowGroundBumpMap->setToolTip(ShadowGroundBumpMap->toolTip());
    ShadowGroundShading->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowGroundShading())));
    ShadowGroundShading->setText(QObject::tr("Ground shading"));
    ShadowPrecision->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowPrecision())));
    labelShadowPrecision->setText(QObject::tr("Precision"));
    labelShadowPrecision->setToolTip(ShadowPrecision->toolTip());
    ShadowSmoothBorder->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowSmoothBorder())));
    labelShadowSmoothBorder->setText(QObject::tr("Smooth border"));
    labelShadowSmoothBorder->setToolTip(ShadowSmoothBorder->toolTip());
    ShadowSpreadSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowSpreadSize())));
    labelShadowSpreadSize->setText(QObject::tr("Spread size"));
    labelShadowSpreadSize->setToolTip(ShadowSpreadSize->toolTip());
    ShadowSpreadSampleSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowSpreadSampleSize())));
    labelShadowSpreadSampleSize->setText(QObject::tr("Spread sample size"));
    labelShadowSpreadSampleSize->setToolTip(ShadowSpreadSampleSize->toolTip());
    ShadowEpsilon->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowEpsilon())));
    labelShadowEpsilon->setText(QObject::tr("Epsilon"));
    labelShadowEpsilon->setToolTip(ShadowEpsilon->toolTip());
    ShadowThreshold->setToolTip(Gui::wrapDocToolTip(QApplication::translate("ViewParams", Gui::ViewParams::docShadowThreshold())));
    labelShadowThreshold->setText(QObject::tr("Threshold"));
    labelShadowThreshold->setToolTip(ShadowThreshold->toolTip());
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsDrawStyles::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        retranslateUi();
    }
    QWidget::changeEvent(e);
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
#include "moc_DlgSettingsDrawStyles.cpp"

// Auto generated code (Gui/PreferencePages/DlgSettingsDrawStyles.py:define_begin)
bool DlgSettingsDrawStyles::Active;
//[[[end]]]

// -----------------------------------------------------------------------------------
// user code start

// setViewProperty(): SyncViewProperty.h, shared with the Render page.


// user code end
// -----------------------------------------------------------------------------------

/*[[[cog
import DlgSettingsDrawStyles
DlgSettingsDrawStyles.define_end()
]]]*/

// Auto generated code (Gui/PreferencePages/DlgSettingsDrawStyles.py:define_end)
DlgSettingsDrawStyles::Synced DlgSettingsDrawStyles::synced;

// Auto generated code (Gui/PreferencePages/DlgSettingsDrawStyles.py:define_end)
void DlgSettingsDrawStyles::snapshot()
{
    synced.HiddenLineSync = ViewParams::getHiddenLineSync();
    synced.HiddenLineFaceColor = ViewParams::getHiddenLineFaceColor();
    synced.HiddenLineColor = ViewParams::getHiddenLineColor();
    synced.HiddenLineBackground = ViewParams::getHiddenLineBackground();
    synced.HiddenLineShaded = ViewParams::getHiddenLineShaded();
    synced.HiddenLineShowOutline = ViewParams::getHiddenLineShowOutline();
    synced.HiddenLinePerFaceOutline = ViewParams::getHiddenLinePerFaceOutline();
    synced.HiddenLineSceneOutline = ViewParams::getHiddenLineSceneOutline();
    synced.HiddenLineOutlineWidth = ViewParams::getHiddenLineOutlineWidth();
    synced.HiddenLineHideFace = ViewParams::getHiddenLineHideFace();
    synced.HiddenLineHideSeam = ViewParams::getHiddenLineHideSeam();
    synced.HiddenLineHideVertex = ViewParams::getHiddenLineHideVertex();
    synced.HiddenLineTransparency = ViewParams::getHiddenLineTransparency();
    synced.HiddenLineWidth = ViewParams::getHiddenLineWidth();
    synced.HiddenLinePointSize = ViewParams::getHiddenLinePointSize();
    synced.ShadowSync = ViewParams::getShadowSync();
    synced.ShadowShowGround = ViewParams::getShadowShowGround();
    synced.ShadowGroundBackFaceCull = ViewParams::getShadowGroundBackFaceCull();
    synced.ShadowGroundColor = ViewParams::getShadowGroundColor();
    synced.ShadowGroundScale = ViewParams::getShadowGroundScale();
    synced.ShadowGroundTransparency = ViewParams::getShadowGroundTransparency();
    synced.ShadowGroundTexture = ViewParams::getShadowGroundTexture();
    synced.ShadowGroundTextureSize = ViewParams::getShadowGroundTextureSize();
    synced.ShadowGroundBumpMap = ViewParams::getShadowGroundBumpMap();
    synced.ShadowGroundShading = ViewParams::getShadowGroundShading();
    synced.ShadowPrecision = ViewParams::getShadowPrecision();
    synced.ShadowSmoothBorder = ViewParams::getShadowSmoothBorder();
    synced.ShadowSpreadSize = ViewParams::getShadowSpreadSize();
    synced.ShadowSpreadSampleSize = ViewParams::getShadowSpreadSampleSize();
    synced.ShadowEpsilon = ViewParams::getShadowEpsilon();
    synced.ShadowThreshold = ViewParams::getShadowThreshold();
}

// Auto generated code (Gui/PreferencePages/DlgSettingsDrawStyles.py:define_end)
void DlgSettingsDrawStyles::onParamChanged(const char *sReason)
{
    // Only a change reaches a view: OK writes every setting of the dialog,
    // and the observer hears each write. A section's Synchronize changed
    // applies all its settings to the views it now names.
    if (!Active || !sReason)
        return;

    if (boost::starts_with(sReason, "HiddenLine")) {
        const long mode = ViewParams::getHiddenLineSync();
        if (boost::equals(sReason, "HiddenLineSync")) {
            if (synced.HiddenLineSync == mode)
                return;
            synced.HiddenLineSync = mode;
            if (mode == 0)
                return;
            synced.HiddenLineFaceColor = ViewParams::getHiddenLineFaceColor();
            setViewProperty<App::PropertyColor>(mode, "HiddenLine_FaceColor", synced.HiddenLineFaceColor);
            synced.HiddenLineColor = ViewParams::getHiddenLineColor();
            setViewProperty<App::PropertyColor>(mode, "HiddenLine_Color", synced.HiddenLineColor);
            synced.HiddenLineBackground = ViewParams::getHiddenLineBackground();
            setViewProperty<App::PropertyColor>(mode, "HiddenLine_Background", synced.HiddenLineBackground);
            synced.HiddenLineShaded = ViewParams::getHiddenLineShaded();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_Shaded", synced.HiddenLineShaded);
            synced.HiddenLineShowOutline = ViewParams::getHiddenLineShowOutline();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_ShowOutline", synced.HiddenLineShowOutline);
            synced.HiddenLinePerFaceOutline = ViewParams::getHiddenLinePerFaceOutline();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_PerFaceOutline", synced.HiddenLinePerFaceOutline);
            synced.HiddenLineSceneOutline = ViewParams::getHiddenLineSceneOutline();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_SceneOutline", synced.HiddenLineSceneOutline);
            synced.HiddenLineOutlineWidth = ViewParams::getHiddenLineOutlineWidth();
            setViewProperty<App::PropertyFloat>(mode, "HiddenLine_OutlineWidth", synced.HiddenLineOutlineWidth);
            synced.HiddenLineHideFace = ViewParams::getHiddenLineHideFace();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideFace", synced.HiddenLineHideFace);
            synced.HiddenLineHideSeam = ViewParams::getHiddenLineHideSeam();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideSeam", synced.HiddenLineHideSeam);
            synced.HiddenLineHideVertex = ViewParams::getHiddenLineHideVertex();
            setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideVertex", synced.HiddenLineHideVertex);
            synced.HiddenLineTransparency = ViewParams::getHiddenLineTransparency();
            setViewProperty<App::PropertyFloat>(mode, "HiddenLine_Transparency", synced.HiddenLineTransparency);
            synced.HiddenLineWidth = ViewParams::getHiddenLineWidth();
            setViewProperty<App::PropertyFloat>(mode, "HiddenLine_Width", synced.HiddenLineWidth);
            synced.HiddenLinePointSize = ViewParams::getHiddenLinePointSize();
            setViewProperty<App::PropertyFloat>(mode, "HiddenLine_PointSize", synced.HiddenLinePointSize);
            return;
        }
        if (boost::equals(sReason, "HiddenLineFaceColor")) {
            if (synced.HiddenLineFaceColor == ViewParams::getHiddenLineFaceColor())
                return;
            synced.HiddenLineFaceColor = ViewParams::getHiddenLineFaceColor();
            if (mode != 0)
                setViewProperty<App::PropertyColor>(mode, "HiddenLine_FaceColor", synced.HiddenLineFaceColor);
            return;
        }
        if (boost::equals(sReason, "HiddenLineColor")) {
            if (synced.HiddenLineColor == ViewParams::getHiddenLineColor())
                return;
            synced.HiddenLineColor = ViewParams::getHiddenLineColor();
            if (mode != 0)
                setViewProperty<App::PropertyColor>(mode, "HiddenLine_Color", synced.HiddenLineColor);
            return;
        }
        if (boost::equals(sReason, "HiddenLineBackground")) {
            if (synced.HiddenLineBackground == ViewParams::getHiddenLineBackground())
                return;
            synced.HiddenLineBackground = ViewParams::getHiddenLineBackground();
            if (mode != 0)
                setViewProperty<App::PropertyColor>(mode, "HiddenLine_Background", synced.HiddenLineBackground);
            return;
        }
        if (boost::equals(sReason, "HiddenLineShaded")) {
            if (synced.HiddenLineShaded == ViewParams::getHiddenLineShaded())
                return;
            synced.HiddenLineShaded = ViewParams::getHiddenLineShaded();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_Shaded", synced.HiddenLineShaded);
            return;
        }
        if (boost::equals(sReason, "HiddenLineShowOutline")) {
            if (synced.HiddenLineShowOutline == ViewParams::getHiddenLineShowOutline())
                return;
            synced.HiddenLineShowOutline = ViewParams::getHiddenLineShowOutline();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_ShowOutline", synced.HiddenLineShowOutline);
            return;
        }
        if (boost::equals(sReason, "HiddenLinePerFaceOutline")) {
            if (synced.HiddenLinePerFaceOutline == ViewParams::getHiddenLinePerFaceOutline())
                return;
            synced.HiddenLinePerFaceOutline = ViewParams::getHiddenLinePerFaceOutline();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_PerFaceOutline", synced.HiddenLinePerFaceOutline);
            return;
        }
        if (boost::equals(sReason, "HiddenLineSceneOutline")) {
            if (synced.HiddenLineSceneOutline == ViewParams::getHiddenLineSceneOutline())
                return;
            synced.HiddenLineSceneOutline = ViewParams::getHiddenLineSceneOutline();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_SceneOutline", synced.HiddenLineSceneOutline);
            return;
        }
        if (boost::equals(sReason, "HiddenLineOutlineWidth")) {
            if (synced.HiddenLineOutlineWidth == ViewParams::getHiddenLineOutlineWidth())
                return;
            synced.HiddenLineOutlineWidth = ViewParams::getHiddenLineOutlineWidth();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "HiddenLine_OutlineWidth", synced.HiddenLineOutlineWidth);
            return;
        }
        if (boost::equals(sReason, "HiddenLineHideFace")) {
            if (synced.HiddenLineHideFace == ViewParams::getHiddenLineHideFace())
                return;
            synced.HiddenLineHideFace = ViewParams::getHiddenLineHideFace();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideFace", synced.HiddenLineHideFace);
            return;
        }
        if (boost::equals(sReason, "HiddenLineHideSeam")) {
            if (synced.HiddenLineHideSeam == ViewParams::getHiddenLineHideSeam())
                return;
            synced.HiddenLineHideSeam = ViewParams::getHiddenLineHideSeam();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideSeam", synced.HiddenLineHideSeam);
            return;
        }
        if (boost::equals(sReason, "HiddenLineHideVertex")) {
            if (synced.HiddenLineHideVertex == ViewParams::getHiddenLineHideVertex())
                return;
            synced.HiddenLineHideVertex = ViewParams::getHiddenLineHideVertex();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "HiddenLine_HideVertex", synced.HiddenLineHideVertex);
            return;
        }
        if (boost::equals(sReason, "HiddenLineTransparency")) {
            if (synced.HiddenLineTransparency == ViewParams::getHiddenLineTransparency())
                return;
            synced.HiddenLineTransparency = ViewParams::getHiddenLineTransparency();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "HiddenLine_Transparency", synced.HiddenLineTransparency);
            return;
        }
        if (boost::equals(sReason, "HiddenLineWidth")) {
            if (synced.HiddenLineWidth == ViewParams::getHiddenLineWidth())
                return;
            synced.HiddenLineWidth = ViewParams::getHiddenLineWidth();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "HiddenLine_Width", synced.HiddenLineWidth);
            return;
        }
        if (boost::equals(sReason, "HiddenLinePointSize")) {
            if (synced.HiddenLinePointSize == ViewParams::getHiddenLinePointSize())
                return;
            synced.HiddenLinePointSize = ViewParams::getHiddenLinePointSize();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "HiddenLine_PointSize", synced.HiddenLinePointSize);
            return;
        }
    }
    else if (boost::starts_with(sReason, "Shadow")) {
        const long mode = ViewParams::getShadowSync();
        if (boost::equals(sReason, "ShadowSync")) {
            if (synced.ShadowSync == mode)
                return;
            synced.ShadowSync = mode;
            if (mode == 0)
                return;
            synced.ShadowShowGround = ViewParams::getShadowShowGround();
            setViewProperty<App::PropertyBool>(mode, "RenderShadow_ShowGround", synced.ShadowShowGround);
            synced.ShadowGroundBackFaceCull = ViewParams::getShadowGroundBackFaceCull();
            setViewProperty<App::PropertyBool>(mode, "RenderShadow_GroundBackFaceCull", synced.ShadowGroundBackFaceCull);
            synced.ShadowGroundColor = ViewParams::getShadowGroundColor();
            setViewProperty<App::PropertyColor>(mode, "RenderShadow_GroundColor", synced.ShadowGroundColor);
            synced.ShadowGroundScale = ViewParams::getShadowGroundScale();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundSizeScale", synced.ShadowGroundScale);
            synced.ShadowGroundTransparency = ViewParams::getShadowGroundTransparency();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundTransparency", synced.ShadowGroundTransparency);
            synced.ShadowGroundTexture = ViewParams::getShadowGroundTexture();
            setViewProperty<App::PropertyFileIncluded>(mode, "RenderShadow_GroundTexture", synced.ShadowGroundTexture);
            synced.ShadowGroundTextureSize = ViewParams::getShadowGroundTextureSize();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundTextureSize", synced.ShadowGroundTextureSize);
            synced.ShadowGroundBumpMap = ViewParams::getShadowGroundBumpMap();
            setViewProperty<App::PropertyFileIncluded>(mode, "RenderShadow_GroundBumpMap", synced.ShadowGroundBumpMap);
            synced.ShadowGroundShading = ViewParams::getShadowGroundShading();
            setViewProperty<App::PropertyBool>(mode, "RenderShadow_GroundShading", synced.ShadowGroundShading);
            synced.ShadowPrecision = ViewParams::getShadowPrecision();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Precision", synced.ShadowPrecision);
            synced.ShadowSmoothBorder = ViewParams::getShadowSmoothBorder();
            setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SmoothBorder", synced.ShadowSmoothBorder);
            synced.ShadowSpreadSize = ViewParams::getShadowSpreadSize();
            setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SpreadSize", synced.ShadowSpreadSize);
            synced.ShadowSpreadSampleSize = ViewParams::getShadowSpreadSampleSize();
            setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SpreadSampleSize", synced.ShadowSpreadSampleSize);
            synced.ShadowEpsilon = ViewParams::getShadowEpsilon();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Epsilon", synced.ShadowEpsilon);
            synced.ShadowThreshold = ViewParams::getShadowThreshold();
            setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Threshold", synced.ShadowThreshold);
            return;
        }
        if (boost::equals(sReason, "ShadowShowGround")) {
            if (synced.ShadowShowGround == ViewParams::getShadowShowGround())
                return;
            synced.ShadowShowGround = ViewParams::getShadowShowGround();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "RenderShadow_ShowGround", synced.ShadowShowGround);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundBackFaceCull")) {
            if (synced.ShadowGroundBackFaceCull == ViewParams::getShadowGroundBackFaceCull())
                return;
            synced.ShadowGroundBackFaceCull = ViewParams::getShadowGroundBackFaceCull();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "RenderShadow_GroundBackFaceCull", synced.ShadowGroundBackFaceCull);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundColor")) {
            if (synced.ShadowGroundColor == ViewParams::getShadowGroundColor())
                return;
            synced.ShadowGroundColor = ViewParams::getShadowGroundColor();
            if (mode != 0)
                setViewProperty<App::PropertyColor>(mode, "RenderShadow_GroundColor", synced.ShadowGroundColor);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundScale")) {
            if (synced.ShadowGroundScale == ViewParams::getShadowGroundScale())
                return;
            synced.ShadowGroundScale = ViewParams::getShadowGroundScale();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundSizeScale", synced.ShadowGroundScale);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundTransparency")) {
            if (synced.ShadowGroundTransparency == ViewParams::getShadowGroundTransparency())
                return;
            synced.ShadowGroundTransparency = ViewParams::getShadowGroundTransparency();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundTransparency", synced.ShadowGroundTransparency);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundTexture")) {
            if (synced.ShadowGroundTexture == ViewParams::getShadowGroundTexture())
                return;
            synced.ShadowGroundTexture = ViewParams::getShadowGroundTexture();
            if (mode != 0)
                setViewProperty<App::PropertyFileIncluded>(mode, "RenderShadow_GroundTexture", synced.ShadowGroundTexture);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundTextureSize")) {
            if (synced.ShadowGroundTextureSize == ViewParams::getShadowGroundTextureSize())
                return;
            synced.ShadowGroundTextureSize = ViewParams::getShadowGroundTextureSize();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_GroundTextureSize", synced.ShadowGroundTextureSize);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundBumpMap")) {
            if (synced.ShadowGroundBumpMap == ViewParams::getShadowGroundBumpMap())
                return;
            synced.ShadowGroundBumpMap = ViewParams::getShadowGroundBumpMap();
            if (mode != 0)
                setViewProperty<App::PropertyFileIncluded>(mode, "RenderShadow_GroundBumpMap", synced.ShadowGroundBumpMap);
            return;
        }
        if (boost::equals(sReason, "ShadowGroundShading")) {
            if (synced.ShadowGroundShading == ViewParams::getShadowGroundShading())
                return;
            synced.ShadowGroundShading = ViewParams::getShadowGroundShading();
            if (mode != 0)
                setViewProperty<App::PropertyBool>(mode, "RenderShadow_GroundShading", synced.ShadowGroundShading);
            return;
        }
        if (boost::equals(sReason, "ShadowPrecision")) {
            if (synced.ShadowPrecision == ViewParams::getShadowPrecision())
                return;
            synced.ShadowPrecision = ViewParams::getShadowPrecision();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Precision", synced.ShadowPrecision);
            return;
        }
        if (boost::equals(sReason, "ShadowSmoothBorder")) {
            if (synced.ShadowSmoothBorder == ViewParams::getShadowSmoothBorder())
                return;
            synced.ShadowSmoothBorder = ViewParams::getShadowSmoothBorder();
            if (mode != 0)
                setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SmoothBorder", synced.ShadowSmoothBorder);
            return;
        }
        if (boost::equals(sReason, "ShadowSpreadSize")) {
            if (synced.ShadowSpreadSize == ViewParams::getShadowSpreadSize())
                return;
            synced.ShadowSpreadSize = ViewParams::getShadowSpreadSize();
            if (mode != 0)
                setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SpreadSize", synced.ShadowSpreadSize);
            return;
        }
        if (boost::equals(sReason, "ShadowSpreadSampleSize")) {
            if (synced.ShadowSpreadSampleSize == ViewParams::getShadowSpreadSampleSize())
                return;
            synced.ShadowSpreadSampleSize = ViewParams::getShadowSpreadSampleSize();
            if (mode != 0)
                setViewProperty<App::PropertyInteger>(mode, "RenderShadow_SpreadSampleSize", synced.ShadowSpreadSampleSize);
            return;
        }
        if (boost::equals(sReason, "ShadowEpsilon")) {
            if (synced.ShadowEpsilon == ViewParams::getShadowEpsilon())
                return;
            synced.ShadowEpsilon = ViewParams::getShadowEpsilon();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Epsilon", synced.ShadowEpsilon);
            return;
        }
        if (boost::equals(sReason, "ShadowThreshold")) {
            if (synced.ShadowThreshold == ViewParams::getShadowThreshold())
                return;
            synced.ShadowThreshold = ViewParams::getShadowThreshold();
            if (mode != 0)
                setViewProperty<App::PropertyFloat>(mode, "RenderShadow_Threshold", synced.ShadowThreshold);
            return;
        }
    }
}
//[[[end]]]
