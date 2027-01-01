/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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
#include "SyncViewProperty.h"

/*[[[cog
import DlgSettingsRender
DlgSettingsRender.define()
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
#include <Gui/RenderParams.h>
#include <Gui/RenderInfo.h>
// Auto generated code (Tools/params_utils.py:preference_dialog_define)
#include <Gui/Widgets.h>
#include "Gui/PreferencePages/DlgSettingsRender.h"
using namespace Gui::Dialog;
/* TRANSLATOR Gui::Dialog::DlgSettingsRender */

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
DlgSettingsRender::DlgSettingsRender(QWidget* parent)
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
    labelSync = new QLabel(this);
    layoutRow->addWidget(labelSync);
    Sync = new Gui::PrefComboBox(this);
    layoutRow->addWidget(Sync);
    Sync->setEntryName("Sync");
    Sync->setParamGrpPath("View/Render");
    for (int i=0; i<4; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        Sync->addItem(QString());
    Sync->setCurrentIndex(Gui::RenderParams::defaultSync());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    labelType = new QLabel(this);
    layoutRow->addWidget(labelType);
    Type = new Gui::PrefComboBox(this);
    layoutRow->addWidget(Type);
    Type->setEntryName("Type");
    Type->setParamGrpPath("View/Render");

    // Auto generated code (Gui/RenderParams.py:init_widget)
    Type->setProperty("prefType", QByteArray());
    Type->addItem(QString(), QByteArray("Default"));
    Type->addItem(QString(), QByteArray("Legacy"));
    for (const std::string &type : Gui::RenderParams::backendTypes())
        Type->addItem(QString::fromUtf8(type.c_str()), QByteArray(type.c_str()));
    Type->setCurrentIndex(Type->findData(QByteArray(
                Gui::RenderParams::defaultType().c_str())));

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);

    // Auto generated code (Gui/PreferencePages/DlgSettingsRender.py:init_widget)
    labelInUse = new QLabel(this);
    labelInUse->setObjectName(QStringLiteral("labelInUse"));
    labelInUse->setTextInteractionFlags(Qt::TextSelectableByMouse);
    labelInUse->setWordWrap(true);
    labelInUse->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layoutRow->addWidget(labelInUse);
    Gui::RenderInfo::follow(labelInUse);

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    labelOutputTransform = new QLabel(this);
    layoutRow->addWidget(labelOutputTransform);
    OutputTransform = new Gui::PrefComboBox(this);
    layoutRow->addWidget(OutputTransform);
    OutputTransform->setEntryName("OutputTransform");
    OutputTransform->setParamGrpPath("View/Render");
    for (int i=0; i<2; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        OutputTransform->addItem(QString());
    OutputTransform->setCurrentIndex(Gui::RenderParams::defaultOutputTransform());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    labelExposure = new QLabel(this);
    layoutRow->addWidget(labelExposure);
    Exposure = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(Exposure);
    Exposure->setRange(-1e9, 1e9);
    Exposure->setValue(Gui::RenderParams::defaultExposure());
    Exposure->setEntryName("Exposure");
    Exposure->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGeneral->addLayout(layoutRow);
    EdgeLines = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(EdgeLines);
    EdgeLines->setChecked(Gui::RenderParams::defaultEdgeLines());
    EdgeLines->setEntryName("EdgeLines");
    EdgeLines->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupIdlerefinement = new QGroupBox(this);
    layout->addWidget(groupIdlerefinement);
    auto layoutHorizIdlerefinement = new QHBoxLayout(groupIdlerefinement);
    auto layoutIdlerefinement = new QVBoxLayout();
    layoutHorizIdlerefinement->addLayout(layoutIdlerefinement);
    layoutHorizIdlerefinement->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutIdlerefinement->addLayout(layoutRow);
    TemporalAccum = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(TemporalAccum);
    TemporalAccum->setChecked(Gui::RenderParams::defaultTemporalAccum());
    TemporalAccum->setEntryName("TemporalAccum");
    TemporalAccum->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutIdlerefinement->addLayout(layoutRow);
    labelTemporalAccumSamples = new QLabel(this);
    layoutRow->addWidget(labelTemporalAccumSamples);
    TemporalAccumSamples = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(TemporalAccumSamples);
    TemporalAccumSamples->setRange(-2147483647, 2147483647);
    TemporalAccumSamples->setValue(Gui::RenderParams::defaultTemporalAccumSamples());
    TemporalAccumSamples->setEntryName("TemporalAccumSamples");
    TemporalAccumSamples->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupScenestreaming = new QGroupBox(this);
    layout->addWidget(groupScenestreaming);
    auto layoutHorizScenestreaming = new QHBoxLayout(groupScenestreaming);
    auto layoutScenestreaming = new QVBoxLayout();
    layoutHorizScenestreaming->addLayout(layoutScenestreaming);
    layoutHorizScenestreaming->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenestreaming->addLayout(layoutRow);
    labelCoarseTessellation = new QLabel(this);
    layoutRow->addWidget(labelCoarseTessellation);
    CoarseTessellation = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(CoarseTessellation);
    CoarseTessellation->setRange(-2147483647, 2147483647);
    CoarseTessellation->setValue(Gui::RenderParams::defaultCoarseTessellation());
    CoarseTessellation->setEntryName("CoarseTessellation");
    CoarseTessellation->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenestreaming->addLayout(layoutRow);
    labelLevelTolerance = new QLabel(this);
    layoutRow->addWidget(labelLevelTolerance);
    LevelTolerance = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(LevelTolerance);
    LevelTolerance->setRange(-1e9, 1e9);
    LevelTolerance->setValue(Gui::RenderParams::defaultLevelTolerance());
    LevelTolerance->setEntryName("LevelTolerance");
    LevelTolerance->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenestreaming->addLayout(layoutRow);
    labelLevelThreads = new QLabel(this);
    layoutRow->addWidget(labelLevelThreads);
    LevelThreads = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(LevelThreads);
    LevelThreads->setRange(-2147483647, 2147483647);
    LevelThreads->setValue(Gui::RenderParams::defaultLevelThreads());
    LevelThreads->setEntryName("LevelThreads");
    LevelThreads->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenestreaming->addLayout(layoutRow);
    labelLevelMemoryFloorMB = new QLabel(this);
    layoutRow->addWidget(labelLevelMemoryFloorMB);
    LevelMemoryFloorMB = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(LevelMemoryFloorMB);
    LevelMemoryFloorMB->setRange(-2147483647, 2147483647);
    LevelMemoryFloorMB->setValue(Gui::RenderParams::defaultLevelMemoryFloorMB());
    LevelMemoryFloorMB->setEntryName("LevelMemoryFloorMB");
    LevelMemoryFloorMB->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenestreaming->addLayout(layoutRow);
    labelGpuMemoryBudgetMB = new QLabel(this);
    layoutRow->addWidget(labelGpuMemoryBudgetMB);
    GpuMemoryBudgetMB = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(GpuMemoryBudgetMB);
    GpuMemoryBudgetMB->setRange(-2147483647, 2147483647);
    GpuMemoryBudgetMB->setValue(Gui::RenderParams::defaultGpuMemoryBudgetMB());
    GpuMemoryBudgetMB->setEntryName("GpuMemoryBudgetMB");
    GpuMemoryBudgetMB->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupAmbientocclusion = new QGroupBox(this);
    layout->addWidget(groupAmbientocclusion);
    auto layoutHorizAmbientocclusion = new QHBoxLayout(groupAmbientocclusion);
    auto layoutAmbientocclusion = new QVBoxLayout();
    layoutHorizAmbientocclusion->addLayout(layoutAmbientocclusion);
    layoutHorizAmbientocclusion->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    AO = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(AO);
    AO->setChecked(Gui::RenderParams::defaultAO());
    AO->setEntryName("AO");
    AO->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    labelAOMethod = new QLabel(this);
    layoutRow->addWidget(labelAOMethod);
    AOMethod = new Gui::PrefComboBox(this);
    layoutRow->addWidget(AOMethod);
    AOMethod->setEntryName("AOMethod");
    AOMethod->setParamGrpPath("View/Render");
    for (int i=0; i<2; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        AOMethod->addItem(QString());
    AOMethod->setCurrentIndex(Gui::RenderParams::defaultAOMethod());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    labelAOSlices = new QLabel(this);
    layoutRow->addWidget(labelAOSlices);
    AOSlices = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(AOSlices);
    AOSlices->setRange(-2147483647, 2147483647);
    AOSlices->setValue(Gui::RenderParams::defaultAOSlices());
    AOSlices->setEntryName("AOSlices");
    AOSlices->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    labelAOSteps = new QLabel(this);
    layoutRow->addWidget(labelAOSteps);
    AOSteps = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(AOSteps);
    AOSteps->setRange(-2147483647, 2147483647);
    AOSteps->setValue(Gui::RenderParams::defaultAOSteps());
    AOSteps->setEntryName("AOSteps");
    AOSteps->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    labelAORadius = new QLabel(this);
    layoutRow->addWidget(labelAORadius);
    AORadius = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(AORadius);
    AORadius->setRange(-1e9, 1e9);
    AORadius->setValue(Gui::RenderParams::defaultAORadius());
    AORadius->setEntryName("AORadius");
    AORadius->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutAmbientocclusion->addLayout(layoutRow);
    labelAOIntensity = new QLabel(this);
    layoutRow->addWidget(labelAOIntensity);
    AOIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(AOIntensity);
    AOIntensity->setRange(-1e9, 1e9);
    AOIntensity->setValue(Gui::RenderParams::defaultAOIntensity());
    AOIntensity->setEntryName("AOIntensity");
    AOIntensity->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupPhysicallybasedshading = new QGroupBox(this);
    layout->addWidget(groupPhysicallybasedshading);
    auto layoutHorizPhysicallybasedshading = new QHBoxLayout(groupPhysicallybasedshading);
    auto layoutPhysicallybasedshading = new QVBoxLayout();
    layoutHorizPhysicallybasedshading->addLayout(layoutPhysicallybasedshading);
    layoutHorizPhysicallybasedshading->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    PBR = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(PBR);
    PBR->setChecked(Gui::RenderParams::defaultPBR());
    PBR->setEntryName("PBR");
    PBR->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    labelPBRMetallic = new QLabel(this);
    layoutRow->addWidget(labelPBRMetallic);
    PBRMetallic = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(PBRMetallic);
    PBRMetallic->setRange(-1e9, 1e9);
    PBRMetallic->setValue(Gui::RenderParams::defaultPBRMetallic());
    PBRMetallic->setEntryName("PBRMetallic");
    PBRMetallic->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    labelPBRRoughness = new QLabel(this);
    layoutRow->addWidget(labelPBRRoughness);
    PBRRoughness = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(PBRRoughness);
    PBRRoughness->setRange(-1e9, 1e9);
    PBRRoughness->setValue(Gui::RenderParams::defaultPBRRoughness());
    PBRRoughness->setEntryName("PBRRoughness");
    PBRRoughness->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    PBRFromSpecular = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(PBRFromSpecular);
    PBRFromSpecular->setChecked(Gui::RenderParams::defaultPBRFromSpecular());
    PBRFromSpecular->setEntryName("PBRFromSpecular");
    PBRFromSpecular->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    PlainPartLook = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(PlainPartLook);
    PlainPartLook->setChecked(Gui::RenderParams::defaultPlainPartLook());
    PlainPartLook->setEntryName("PlainPartLook");
    PlainPartLook->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    labelShininessMapping = new QLabel(this);
    layoutRow->addWidget(labelShininessMapping);
    ShininessMapping = new Gui::PrefComboBox(this);
    layoutRow->addWidget(ShininessMapping);
    ShininessMapping->setEntryName("ShininessMapping");
    ShininessMapping->setParamGrpPath("View/Render");
    for (int i=0; i<2; ++i) // Auto generated code (Tools/params_utils.py:init_widget)
        ShininessMapping->addItem(QString());
    ShininessMapping->setCurrentIndex(Gui::RenderParams::defaultShininessMapping());

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutPhysicallybasedshading->addLayout(layoutRow);
    labelPBREnvIntensity = new QLabel(this);
    layoutRow->addWidget(labelPBREnvIntensity);
    PBREnvIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(PBREnvIntensity);
    PBREnvIntensity->setRange(-1e9, 1e9);
    PBREnvIntensity->setValue(Gui::RenderParams::defaultPBREnvIntensity());
    PBREnvIntensity->setEntryName("PBREnvIntensity");
    PBREnvIntensity->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupBumpmapping = new QGroupBox(this);
    layout->addWidget(groupBumpmapping);
    auto layoutHorizBumpmapping = new QHBoxLayout(groupBumpmapping);
    auto layoutBumpmapping = new QVBoxLayout();
    layoutHorizBumpmapping->addLayout(layoutBumpmapping);
    layoutHorizBumpmapping->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBumpmapping->addLayout(layoutRow);
    labelBumpScale = new QLabel(this);
    layoutRow->addWidget(labelBumpScale);
    BumpScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(BumpScale);
    BumpScale->setRange(-1e9, 1e9);
    BumpScale->setValue(Gui::RenderParams::defaultBumpScale());
    BumpScale->setEntryName("BumpScale");
    BumpScale->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBumpmapping->addLayout(layoutRow);
    Parallax = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(Parallax);
    Parallax->setChecked(Gui::RenderParams::defaultParallax());
    Parallax->setEntryName("Parallax");
    Parallax->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupVolumetriclighting = new QGroupBox(this);
    layout->addWidget(groupVolumetriclighting);
    auto layoutHorizVolumetriclighting = new QHBoxLayout(groupVolumetriclighting);
    auto layoutVolumetriclighting = new QVBoxLayout();
    layoutHorizVolumetriclighting->addLayout(layoutVolumetriclighting);
    layoutHorizVolumetriclighting->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    Volumetric = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(Volumetric);
    Volumetric->setChecked(Gui::RenderParams::defaultVolumetric());
    Volumetric->setEntryName("Volumetric");
    Volumetric->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    labelVolumetricIntensity = new QLabel(this);
    layoutRow->addWidget(labelVolumetricIntensity);
    VolumetricIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(VolumetricIntensity);
    VolumetricIntensity->setRange(-1e9, 1e9);
    VolumetricIntensity->setValue(Gui::RenderParams::defaultVolumetricIntensity());
    VolumetricIntensity->setEntryName("VolumetricIntensity");
    VolumetricIntensity->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    labelVolumetricDensity = new QLabel(this);
    layoutRow->addWidget(labelVolumetricDensity);
    VolumetricDensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(VolumetricDensity);
    VolumetricDensity->setRange(-1e9, 1e9);
    VolumetricDensity->setValue(Gui::RenderParams::defaultVolumetricDensity());
    VolumetricDensity->setEntryName("VolumetricDensity");
    VolumetricDensity->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    Caustics = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(Caustics);
    Caustics->setChecked(Gui::RenderParams::defaultCaustics());
    Caustics->setEntryName("Caustics");
    Caustics->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    labelCausticsIntensity = new QLabel(this);
    layoutRow->addWidget(labelCausticsIntensity);
    CausticsIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(CausticsIntensity);
    CausticsIntensity->setRange(-1e9, 1e9);
    CausticsIntensity->setValue(Gui::RenderParams::defaultCausticsIntensity());
    CausticsIntensity->setEntryName("CausticsIntensity");
    CausticsIntensity->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    labelCausticsScale = new QLabel(this);
    layoutRow->addWidget(labelCausticsScale);
    CausticsScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(CausticsScale);
    CausticsScale->setRange(-1e9, 1e9);
    CausticsScale->setValue(Gui::RenderParams::defaultCausticsScale());
    CausticsScale->setEntryName("CausticsScale");
    CausticsScale->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutVolumetriclighting->addLayout(layoutRow);
    labelCausticsSpeed = new QLabel(this);
    layoutRow->addWidget(labelCausticsSpeed);
    CausticsSpeed = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(CausticsSpeed);
    CausticsSpeed->setRange(-1e9, 1e9);
    CausticsSpeed->setValue(Gui::RenderParams::defaultCausticsSpeed());
    CausticsSpeed->setEntryName("CausticsSpeed");
    CausticsSpeed->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupWatersurface = new QGroupBox(this);
    layout->addWidget(groupWatersurface);
    auto layoutHorizWatersurface = new QHBoxLayout(groupWatersurface);
    auto layoutWatersurface = new QVBoxLayout();
    layoutHorizWatersurface->addLayout(layoutWatersurface);
    layoutHorizWatersurface->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutWatersurface->addLayout(layoutRow);
    WaterSurface = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(WaterSurface);
    WaterSurface->setChecked(Gui::RenderParams::defaultWaterSurface());
    WaterSurface->setEntryName("WaterSurface");
    WaterSurface->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutWatersurface->addLayout(layoutRow);
    labelWaterWaveStrength = new QLabel(this);
    layoutRow->addWidget(labelWaterWaveStrength);
    WaterWaveStrength = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(WaterWaveStrength);
    WaterWaveStrength->setRange(-1e9, 1e9);
    WaterWaveStrength->setValue(Gui::RenderParams::defaultWaterWaveStrength());
    WaterWaveStrength->setEntryName("WaterWaveStrength");
    WaterWaveStrength->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutWatersurface->addLayout(layoutRow);
    labelWaterWaveScale = new QLabel(this);
    layoutRow->addWidget(labelWaterWaveScale);
    WaterWaveScale = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(WaterWaveScale);
    WaterWaveScale->setRange(-1e9, 1e9);
    WaterWaveScale->setValue(Gui::RenderParams::defaultWaterWaveScale());
    WaterWaveScale->setEntryName("WaterWaveScale");
    WaterWaveScale->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutWatersurface->addLayout(layoutRow);
    labelWaterWaveSpeed = new QLabel(this);
    layoutRow->addWidget(labelWaterWaveSpeed);
    WaterWaveSpeed = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(WaterWaveSpeed);
    WaterWaveSpeed->setRange(-1e9, 1e9);
    WaterWaveSpeed->setValue(Gui::RenderParams::defaultWaterWaveSpeed());
    WaterWaveSpeed->setEntryName("WaterWaveSpeed");
    WaterWaveSpeed->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupBloom = new QGroupBox(this);
    layout->addWidget(groupBloom);
    auto layoutHorizBloom = new QHBoxLayout(groupBloom);
    auto layoutBloom = new QVBoxLayout();
    layoutHorizBloom->addLayout(layoutBloom);
    layoutHorizBloom->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBloom->addLayout(layoutRow);
    Bloom = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(Bloom);
    Bloom->setChecked(Gui::RenderParams::defaultBloom());
    Bloom->setEntryName("Bloom");
    Bloom->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBloom->addLayout(layoutRow);
    labelBloomThreshold = new QLabel(this);
    layoutRow->addWidget(labelBloomThreshold);
    BloomThreshold = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(BloomThreshold);
    BloomThreshold->setRange(-1e9, 1e9);
    BloomThreshold->setValue(Gui::RenderParams::defaultBloomThreshold());
    BloomThreshold->setEntryName("BloomThreshold");
    BloomThreshold->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBloom->addLayout(layoutRow);
    labelBloomIntensity = new QLabel(this);
    layoutRow->addWidget(labelBloomIntensity);
    BloomIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(BloomIntensity);
    BloomIntensity->setRange(-1e9, 1e9);
    BloomIntensity->setValue(Gui::RenderParams::defaultBloomIntensity());
    BloomIntensity->setEntryName("BloomIntensity");
    BloomIntensity->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutBloom->addLayout(layoutRow);
    labelBloomRadius = new QLabel(this);
    layoutRow->addWidget(labelBloomRadius);
    BloomRadius = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(BloomRadius);
    BloomRadius->setRange(-1e9, 1e9);
    BloomRadius->setValue(Gui::RenderParams::defaultBloomRadius());
    BloomRadius->setEntryName("BloomRadius");
    BloomRadius->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupScenelightextras = new QGroupBox(this);
    layout->addWidget(groupScenelightextras);
    auto layoutHorizScenelightextras = new QHBoxLayout(groupScenelightextras);
    auto layoutScenelightextras = new QVBoxLayout();
    layoutHorizScenelightextras->addLayout(layoutScenelightextras);
    layoutHorizScenelightextras->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenelightextras->addLayout(layoutRow);
    SunDisc = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(SunDisc);
    SunDisc->setChecked(Gui::RenderParams::defaultSunDisc());
    SunDisc->setEntryName("SunDisc");
    SunDisc->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutScenelightextras->addLayout(layoutRow);
    labelSunDiscSize = new QLabel(this);
    layoutRow->addWidget(labelSunDiscSize);
    SunDiscSize = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(SunDiscSize);
    SunDiscSize->setRange(-1e9, 1e9);
    SunDiscSize->setValue(Gui::RenderParams::defaultSunDiscSize());
    SunDiscSize->setEntryName("SunDiscSize");
    SunDiscSize->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupGroundreflection = new QGroupBox(this);
    layout->addWidget(groupGroundreflection);
    auto layoutHorizGroundreflection = new QHBoxLayout(groupGroundreflection);
    auto layoutGroundreflection = new QVBoxLayout();
    layoutHorizGroundreflection->addLayout(layoutGroundreflection);
    layoutHorizGroundreflection->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGroundreflection->addLayout(layoutRow);
    GroundReflection = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(GroundReflection);
    GroundReflection->setChecked(Gui::RenderParams::defaultGroundReflection());
    GroundReflection->setEntryName("GroundReflection");
    GroundReflection->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGroundreflection->addLayout(layoutRow);
    labelGroundReflectionIntensity = new QLabel(this);
    layoutRow->addWidget(labelGroundReflectionIntensity);
    GroundReflectionIntensity = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(GroundReflectionIntensity);
    GroundReflectionIntensity->setRange(-1e9, 1e9);
    GroundReflectionIntensity->setValue(Gui::RenderParams::defaultGroundReflectionIntensity());
    GroundReflectionIntensity->setEntryName("GroundReflectionIntensity");
    GroundReflectionIntensity->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutGroundreflection->addLayout(layoutRow);
    labelGroundReflectionIntensityClassic = new QLabel(this);
    layoutRow->addWidget(labelGroundReflectionIntensityClassic);
    GroundReflectionIntensityClassic = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(GroundReflectionIntensityClassic);
    GroundReflectionIntensityClassic->setRange(-1e9, 1e9);
    GroundReflectionIntensityClassic->setValue(Gui::RenderParams::defaultGroundReflectionIntensityClassic());
    GroundReflectionIntensityClassic->setEntryName("GroundReflectionIntensityClassic");
    GroundReflectionIntensityClassic->setParamGrpPath("View/Render");


    // Auto generated code (Tools/params_utils.py:widgets_init)
    groupExternalshadingCycles = new QGroupBox(this);
    layout->addWidget(groupExternalshadingCycles);
    auto layoutHorizExternalshadingCycles = new QHBoxLayout(groupExternalshadingCycles);
    auto layoutExternalshadingCycles = new QVBoxLayout();
    layoutHorizExternalshadingCycles->addLayout(layoutExternalshadingCycles);
    layoutHorizExternalshadingCycles->addStretch();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    labelCyclesDevice = new QLabel(this);
    layoutRow->addWidget(labelCyclesDevice);
    CyclesDevice = new Gui::PrefLineEdit(this);
    layoutRow->addWidget(CyclesDevice);
    CyclesDevice->setText(QString::fromUtf8(Gui::RenderParams::defaultCyclesDevice().c_str()));
    CyclesDevice->setEntryName("CyclesDevice");
    CyclesDevice->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    labelCyclesSamples = new QLabel(this);
    layoutRow->addWidget(labelCyclesSamples);
    CyclesSamples = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(CyclesSamples);
    CyclesSamples->setRange(-2147483647, 2147483647);
    CyclesSamples->setValue(Gui::RenderParams::defaultCyclesSamples());
    CyclesSamples->setEntryName("CyclesSamples");
    CyclesSamples->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    labelCyclesTimeLimit = new QLabel(this);
    layoutRow->addWidget(labelCyclesTimeLimit);
    CyclesTimeLimit = new Gui::PrefDoubleSpinBox(this);
    layoutRow->addWidget(CyclesTimeLimit);
    CyclesTimeLimit->setRange(-1e9, 1e9);
    CyclesTimeLimit->setValue(Gui::RenderParams::defaultCyclesTimeLimit());
    CyclesTimeLimit->setEntryName("CyclesTimeLimit");
    CyclesTimeLimit->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    CyclesDenoise = new Gui::PrefCheckBox(this);
    layoutRow->addWidget(CyclesDenoise);
    CyclesDenoise->setChecked(Gui::RenderParams::defaultCyclesDenoise());
    CyclesDenoise->setEntryName("CyclesDenoise");
    CyclesDenoise->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    labelCyclesPixelSize = new QLabel(this);
    layoutRow->addWidget(labelCyclesPixelSize);
    CyclesPixelSize = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(CyclesPixelSize);
    CyclesPixelSize->setRange(-2147483647, 2147483647);
    CyclesPixelSize->setValue(Gui::RenderParams::defaultCyclesPixelSize());
    CyclesPixelSize->setEntryName("CyclesPixelSize");
    CyclesPixelSize->setParamGrpPath("View/Render");

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutRow = new QHBoxLayout();

    // Auto generated code (Tools/params_utils.py:widgets_init)
    layoutExternalshadingCycles->addLayout(layoutRow);
    labelCyclesMaxStreams = new QLabel(this);
    layoutRow->addWidget(labelCyclesMaxStreams);
    CyclesMaxStreams = new Gui::PrefSpinBox(this);
    layoutRow->addWidget(CyclesMaxStreams);
    CyclesMaxStreams->setRange(-2147483647, 2147483647);
    CyclesMaxStreams->setValue(Gui::RenderParams::defaultCyclesMaxStreams());
    CyclesMaxStreams->setEntryName("CyclesMaxStreams");
    CyclesMaxStreams->setParamGrpPath("View/Render");
    layout->addItem(new QSpacerItem(40, 20, QSizePolicy::Fixed, QSizePolicy::Expanding));
    retranslateUi();
    // Auto generated code (Tools/params_utils.py:preference_dialog_define)
    snapshot();
    Active = true;
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
DlgSettingsRender::~DlgSettingsRender()
{
    Active = false;
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsRender::saveSettings()
{
    // Auto generated code (Tools/params_utils.py:widgets_save)
    Sync->onSave();
    Type->onSave();
    OutputTransform->onSave();
    Exposure->onSave();
    EdgeLines->onSave();
    TemporalAccum->onSave();
    TemporalAccumSamples->onSave();
    CoarseTessellation->onSave();
    LevelTolerance->onSave();
    LevelThreads->onSave();
    LevelMemoryFloorMB->onSave();
    GpuMemoryBudgetMB->onSave();
    AO->onSave();
    AOMethod->onSave();
    AOSlices->onSave();
    AOSteps->onSave();
    AORadius->onSave();
    AOIntensity->onSave();
    PBR->onSave();
    PBRMetallic->onSave();
    PBRRoughness->onSave();
    PBRFromSpecular->onSave();
    PlainPartLook->onSave();
    ShininessMapping->onSave();
    PBREnvIntensity->onSave();
    BumpScale->onSave();
    Parallax->onSave();
    Volumetric->onSave();
    VolumetricIntensity->onSave();
    VolumetricDensity->onSave();
    Caustics->onSave();
    CausticsIntensity->onSave();
    CausticsScale->onSave();
    CausticsSpeed->onSave();
    WaterSurface->onSave();
    WaterWaveStrength->onSave();
    WaterWaveScale->onSave();
    WaterWaveSpeed->onSave();
    Bloom->onSave();
    BloomThreshold->onSave();
    BloomIntensity->onSave();
    BloomRadius->onSave();
    SunDisc->onSave();
    SunDiscSize->onSave();
    GroundReflection->onSave();
    GroundReflectionIntensity->onSave();
    GroundReflectionIntensityClassic->onSave();
    CyclesDevice->onSave();
    CyclesSamples->onSave();
    CyclesTimeLimit->onSave();
    CyclesDenoise->onSave();
    CyclesPixelSize->onSave();
    CyclesMaxStreams->onSave();
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsRender::loadSettings()
{
    // Auto generated code (Tools/params_utils.py:widgets_restore)
    Sync->onRestore();
    Type->onRestore();
    OutputTransform->onRestore();
    Exposure->onRestore();
    EdgeLines->onRestore();
    TemporalAccum->onRestore();
    TemporalAccumSamples->onRestore();
    CoarseTessellation->onRestore();
    LevelTolerance->onRestore();
    LevelThreads->onRestore();
    LevelMemoryFloorMB->onRestore();
    GpuMemoryBudgetMB->onRestore();
    AO->onRestore();
    AOMethod->onRestore();
    AOSlices->onRestore();
    AOSteps->onRestore();
    AORadius->onRestore();
    AOIntensity->onRestore();
    PBR->onRestore();
    PBRMetallic->onRestore();
    PBRRoughness->onRestore();
    PBRFromSpecular->onRestore();
    PlainPartLook->onRestore();
    ShininessMapping->onRestore();
    PBREnvIntensity->onRestore();
    BumpScale->onRestore();
    Parallax->onRestore();
    Volumetric->onRestore();
    VolumetricIntensity->onRestore();
    VolumetricDensity->onRestore();
    Caustics->onRestore();
    CausticsIntensity->onRestore();
    CausticsScale->onRestore();
    CausticsSpeed->onRestore();
    WaterSurface->onRestore();
    WaterWaveStrength->onRestore();
    WaterWaveScale->onRestore();
    WaterWaveSpeed->onRestore();
    Bloom->onRestore();
    BloomThreshold->onRestore();
    BloomIntensity->onRestore();
    BloomRadius->onRestore();
    SunDisc->onRestore();
    SunDiscSize->onRestore();
    GroundReflection->onRestore();
    GroundReflectionIntensity->onRestore();
    GroundReflectionIntensityClassic->onRestore();
    CyclesDevice->onRestore();
    CyclesSamples->onRestore();
    CyclesTimeLimit->onRestore();
    CyclesDenoise->onRestore();
    CyclesPixelSize->onRestore();
    CyclesMaxStreams->onRestore();
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsRender::retranslateUi()
{
    setWindowTitle(QObject::tr("Render engine"));
    groupGeneral->setTitle(QObject::tr("General"));
    Sync->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docSync())));
    labelSync->setText(QObject::tr("Synchronize"));
    labelSync->setToolTip(Sync->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    Sync->setItemText(0, QObject::tr("None"));
    Sync->setItemData(0, QObject::tr("No change to opened document"), Qt::ToolTipRole);
    Sync->setItemText(1, QObject::tr("Apply to active view"));
    Sync->setItemData(1, QObject::tr("Auto apply changed setting to the current active view"), Qt::ToolTipRole);
    Sync->setItemText(2, QObject::tr("Apply to active document"));
    Sync->setItemData(2, QObject::tr("Auto apply changed setting to all views of the current active document"), Qt::ToolTipRole);
    Sync->setItemText(3, QObject::tr("Apply to all open documents"));
    Sync->setItemData(3, QObject::tr("Auto apply changed setting to all opened documents"), Qt::ToolTipRole);
    Type->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docType())));
    labelType->setText(QObject::tr("Renderer type"));
    labelType->setToolTip(Type->toolTip());
    // Auto generated code (Gui/RenderParams.py:retranslate)
    Type->setItemText(0, QObject::tr("Default (the render engine)"));
    Type->setItemText(1, QObject::tr("Legacy (Coin, without the render engine)"));
    OutputTransform->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docOutputTransform())));
    labelOutputTransform->setText(QObject::tr("Output colour transform"));
    labelOutputTransform->setToolTip(OutputTransform->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    OutputTransform->setItemText(0, QObject::tr("Off"));
    OutputTransform->setItemText(1, QObject::tr("sRGB"));
    Exposure->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docExposure())));
    labelExposure->setText(QObject::tr("Exposure"));
    labelExposure->setToolTip(Exposure->toolTip());
    EdgeLines->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docEdgeLines())));
    EdgeLines->setText(QObject::tr("Edge lines"));
    groupIdlerefinement->setTitle(QObject::tr("Idle refinement"));
    TemporalAccum->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docTemporalAccum())));
    TemporalAccum->setText(QObject::tr("Idle temporal accumulation"));
    TemporalAccumSamples->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docTemporalAccumSamples())));
    labelTemporalAccumSamples->setText(QObject::tr("Idle accumulation samples"));
    labelTemporalAccumSamples->setToolTip(TemporalAccumSamples->toolTip());
    groupScenestreaming->setTitle(QObject::tr("Scene streaming"));
    CoarseTessellation->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCoarseTessellation())));
    labelCoarseTessellation->setText(QObject::tr("Coarse tessellation level"));
    labelCoarseTessellation->setToolTip(CoarseTessellation->toolTip());
    LevelTolerance->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docLevelTolerance())));
    labelLevelTolerance->setText(QObject::tr("Level tolerance"));
    labelLevelTolerance->setToolTip(LevelTolerance->toolTip());
    LevelThreads->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docLevelThreads())));
    labelLevelThreads->setText(QObject::tr("Level build threads"));
    labelLevelThreads->setToolTip(LevelThreads->toolTip());
    LevelMemoryFloorMB->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docLevelMemoryFloorMB())));
    labelLevelMemoryFloorMB->setText(QObject::tr("Level memory floor (MB)"));
    labelLevelMemoryFloorMB->setToolTip(LevelMemoryFloorMB->toolTip());
    GpuMemoryBudgetMB->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docGpuMemoryBudgetMB())));
    labelGpuMemoryBudgetMB->setText(QObject::tr("GPU memory budget (MB)"));
    labelGpuMemoryBudgetMB->setToolTip(GpuMemoryBudgetMB->toolTip());
    groupAmbientocclusion->setTitle(QObject::tr("Ambient occlusion"));
    AO->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAO())));
    AO->setText(QObject::tr("Ambient occlusion"));
    AOMethod->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAOMethod())));
    labelAOMethod->setText(QObject::tr("AO method"));
    labelAOMethod->setToolTip(AOMethod->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    AOMethod->setItemText(0, QObject::tr("SSAO (hemisphere)"));
    AOMethod->setItemText(1, QObject::tr("GTAO (horizon)"));
    AOSlices->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAOSlices())));
    labelAOSlices->setText(QObject::tr("GTAO slices"));
    labelAOSlices->setToolTip(AOSlices->toolTip());
    AOSteps->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAOSteps())));
    labelAOSteps->setText(QObject::tr("GTAO steps"));
    labelAOSteps->setToolTip(AOSteps->toolTip());
    AORadius->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAORadius())));
    labelAORadius->setText(QObject::tr("Sample radius"));
    labelAORadius->setToolTip(AORadius->toolTip());
    AOIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docAOIntensity())));
    labelAOIntensity->setText(QObject::tr("Intensity"));
    labelAOIntensity->setToolTip(AOIntensity->toolTip());
    groupPhysicallybasedshading->setTitle(QObject::tr("Physically based shading"));
    PBR->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPBR())));
    PBR->setText(QObject::tr("Physically based shading"));
    PBRMetallic->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPBRMetallic())));
    labelPBRMetallic->setText(QObject::tr("Metallic"));
    labelPBRMetallic->setToolTip(PBRMetallic->toolTip());
    PBRRoughness->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPBRRoughness())));
    labelPBRRoughness->setText(QObject::tr("Roughness"));
    labelPBRRoughness->setToolTip(PBRRoughness->toolTip());
    PBRFromSpecular->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPBRFromSpecular())));
    PBRFromSpecular->setText(QObject::tr("Specular to metallic"));
    PlainPartLook->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPlainPartLook())));
    PlainPartLook->setText(QObject::tr("Look for parts without a material"));
    ShininessMapping->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docShininessMapping())));
    labelShininessMapping->setText(QObject::tr("Shininess mapping"));
    labelShininessMapping->setToolTip(ShininessMapping->toolTip());
    // Auto generated code (Tools/params_utils.py:retranslate)
    ShininessMapping->setItemText(0, QObject::tr("GL exponent"));
    ShininessMapping->setItemText(1, QObject::tr("Full range"));
    PBREnvIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docPBREnvIntensity())));
    labelPBREnvIntensity->setText(QObject::tr("Environment brightness"));
    labelPBREnvIntensity->setToolTip(PBREnvIntensity->toolTip());
    groupBumpmapping->setTitle(QObject::tr("Bump mapping"));
    BumpScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docBumpScale())));
    labelBumpScale->setText(QObject::tr("Bump strength"));
    labelBumpScale->setToolTip(BumpScale->toolTip());
    Parallax->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docParallax())));
    Parallax->setText(QObject::tr("Parallax occlusion mapping"));
    groupVolumetriclighting->setTitle(QObject::tr("Volumetric lighting"));
    Volumetric->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docVolumetric())));
    Volumetric->setText(QObject::tr("Light shafts"));
    VolumetricIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docVolumetricIntensity())));
    labelVolumetricIntensity->setText(QObject::tr("Intensity"));
    labelVolumetricIntensity->setToolTip(VolumetricIntensity->toolTip());
    VolumetricDensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docVolumetricDensity())));
    labelVolumetricDensity->setText(QObject::tr("Medium density"));
    labelVolumetricDensity->setToolTip(VolumetricDensity->toolTip());
    Caustics->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCaustics())));
    Caustics->setText(QObject::tr("Water caustics"));
    CausticsIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCausticsIntensity())));
    labelCausticsIntensity->setText(QObject::tr("Caustics intensity"));
    labelCausticsIntensity->setToolTip(CausticsIntensity->toolTip());
    CausticsScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCausticsScale())));
    labelCausticsScale->setText(QObject::tr("Caustics scale"));
    labelCausticsScale->setToolTip(CausticsScale->toolTip());
    CausticsSpeed->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCausticsSpeed())));
    labelCausticsSpeed->setText(QObject::tr("Caustics speed"));
    labelCausticsSpeed->setToolTip(CausticsSpeed->toolTip());
    groupWatersurface->setTitle(QObject::tr("Water surface"));
    WaterSurface->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docWaterSurface())));
    WaterSurface->setText(QObject::tr("Water surface"));
    WaterWaveStrength->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docWaterWaveStrength())));
    labelWaterWaveStrength->setText(QObject::tr("Wave strength"));
    labelWaterWaveStrength->setToolTip(WaterWaveStrength->toolTip());
    WaterWaveScale->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docWaterWaveScale())));
    labelWaterWaveScale->setText(QObject::tr("Wave scale"));
    labelWaterWaveScale->setToolTip(WaterWaveScale->toolTip());
    WaterWaveSpeed->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docWaterWaveSpeed())));
    labelWaterWaveSpeed->setText(QObject::tr("Wave speed"));
    labelWaterWaveSpeed->setToolTip(WaterWaveSpeed->toolTip());
    groupBloom->setTitle(QObject::tr("Bloom"));
    Bloom->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docBloom())));
    Bloom->setText(QObject::tr("Bloom"));
    BloomThreshold->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docBloomThreshold())));
    labelBloomThreshold->setText(QObject::tr("Bloom threshold"));
    labelBloomThreshold->setToolTip(BloomThreshold->toolTip());
    BloomIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docBloomIntensity())));
    labelBloomIntensity->setText(QObject::tr("Bloom intensity"));
    labelBloomIntensity->setToolTip(BloomIntensity->toolTip());
    BloomRadius->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docBloomRadius())));
    labelBloomRadius->setText(QObject::tr("Bloom radius"));
    labelBloomRadius->setToolTip(BloomRadius->toolTip());
    groupScenelightextras->setTitle(QObject::tr("Scene light extras"));
    SunDisc->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docSunDisc())));
    SunDisc->setText(QObject::tr("Sun disc"));
    SunDiscSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docSunDiscSize())));
    labelSunDiscSize->setText(QObject::tr("Sun disc size"));
    labelSunDiscSize->setToolTip(SunDiscSize->toolTip());
    groupGroundreflection->setTitle(QObject::tr("Ground reflection"));
    GroundReflection->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docGroundReflection())));
    GroundReflection->setText(QObject::tr("Ground reflection"));
    GroundReflectionIntensity->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docGroundReflectionIntensity())));
    labelGroundReflectionIntensity->setText(QObject::tr("Reflection intensity"));
    labelGroundReflectionIntensity->setToolTip(GroundReflectionIntensity->toolTip());
    GroundReflectionIntensityClassic->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docGroundReflectionIntensityClassic())));
    labelGroundReflectionIntensityClassic->setText(QObject::tr("Reflection intensity in Classic"));
    labelGroundReflectionIntensityClassic->setToolTip(GroundReflectionIntensityClassic->toolTip());
    groupExternalshadingCycles->setTitle(QObject::tr("External shading (Cycles)"));
    CyclesDevice->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesDevice())));
    labelCyclesDevice->setText(QObject::tr("Cycles device"));
    labelCyclesDevice->setToolTip(CyclesDevice->toolTip());
    CyclesSamples->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesSamples())));
    labelCyclesSamples->setText(QObject::tr("Cycles samples"));
    labelCyclesSamples->setToolTip(CyclesSamples->toolTip());
    CyclesTimeLimit->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesTimeLimit())));
    labelCyclesTimeLimit->setText(QObject::tr("Cycles time limit"));
    labelCyclesTimeLimit->setToolTip(CyclesTimeLimit->toolTip());
    CyclesDenoise->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesDenoise())));
    CyclesDenoise->setText(QObject::tr("Cycles denoise"));
    CyclesPixelSize->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesPixelSize())));
    labelCyclesPixelSize->setText(QObject::tr("Cycles pixel size"));
    labelCyclesPixelSize->setToolTip(CyclesPixelSize->toolTip());
    CyclesMaxStreams->setToolTip(Gui::wrapDocToolTip(QApplication::translate("RenderParams", Gui::RenderParams::docCyclesMaxStreams())));
    labelCyclesMaxStreams->setText(QObject::tr("Cycles served sessions"));
    labelCyclesMaxStreams->setToolTip(CyclesMaxStreams->toolTip());
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
void DlgSettingsRender::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        retranslateUi();
    }
    QWidget::changeEvent(e);
}

// Auto generated code (Tools/params_utils.py:preference_dialog_define)
#include "moc_DlgSettingsRender.cpp"

// Auto generated code (Gui/PreferencePages/DlgSettingsRender.py:define)
DlgSettingsRender::Synced DlgSettingsRender::synced;
bool DlgSettingsRender::Active;

// Auto generated code (Gui/PreferencePages/DlgSettingsRender.py:define)
void DlgSettingsRender::snapshot()
{
    synced.Sync = RenderParams::getSync();
    synced.OutputTransform = RenderParams::getOutputTransform();
    synced.Exposure = RenderParams::getExposure();
    synced.EdgeLines = RenderParams::getEdgeLines();
    synced.TemporalAccum = RenderParams::getTemporalAccum();
    synced.TemporalAccumSamples = RenderParams::getTemporalAccumSamples();
    synced.CoarseTessellation = RenderParams::getCoarseTessellation();
    synced.LevelTolerance = RenderParams::getLevelTolerance();
    synced.AO = RenderParams::getAO();
    synced.AOMethod = RenderParams::getAOMethod();
    synced.AOSlices = RenderParams::getAOSlices();
    synced.AOSteps = RenderParams::getAOSteps();
    synced.AORadius = RenderParams::getAORadius();
    synced.AOIntensity = RenderParams::getAOIntensity();
    synced.PBR = RenderParams::getPBR();
    synced.PBRMetallic = RenderParams::getPBRMetallic();
    synced.PBRRoughness = RenderParams::getPBRRoughness();
    synced.PBRFromSpecular = RenderParams::getPBRFromSpecular();
    synced.PlainPartLook = RenderParams::getPlainPartLook();
    synced.ShininessMapping = RenderParams::getShininessMapping();
    synced.PBREnvIntensity = RenderParams::getPBREnvIntensity();
    synced.BumpScale = RenderParams::getBumpScale();
    synced.Parallax = RenderParams::getParallax();
    synced.Volumetric = RenderParams::getVolumetric();
    synced.VolumetricIntensity = RenderParams::getVolumetricIntensity();
    synced.VolumetricDensity = RenderParams::getVolumetricDensity();
    synced.Caustics = RenderParams::getCaustics();
    synced.CausticsIntensity = RenderParams::getCausticsIntensity();
    synced.CausticsScale = RenderParams::getCausticsScale();
    synced.CausticsSpeed = RenderParams::getCausticsSpeed();
    synced.WaterSurface = RenderParams::getWaterSurface();
    synced.WaterWaveStrength = RenderParams::getWaterWaveStrength();
    synced.WaterWaveScale = RenderParams::getWaterWaveScale();
    synced.WaterWaveSpeed = RenderParams::getWaterWaveSpeed();
    synced.Bloom = RenderParams::getBloom();
    synced.BloomThreshold = RenderParams::getBloomThreshold();
    synced.BloomIntensity = RenderParams::getBloomIntensity();
    synced.BloomRadius = RenderParams::getBloomRadius();
    synced.SunDisc = RenderParams::getSunDisc();
    synced.SunDiscSize = RenderParams::getSunDiscSize();
    synced.GroundReflection = RenderParams::getGroundReflection();
    synced.GroundReflectionIntensity = RenderParams::getGroundReflectionIntensity();
    synced.GroundReflectionIntensityClassic = RenderParams::getGroundReflectionIntensityClassic();
    synced.CyclesSamples = RenderParams::getCyclesSamples();
    synced.CyclesTimeLimit = RenderParams::getCyclesTimeLimit();
    synced.CyclesDenoise = RenderParams::getCyclesDenoise();
    synced.CyclesPixelSize = RenderParams::getCyclesPixelSize();
}

// Auto generated code (Gui/PreferencePages/DlgSettingsRender.py:define)
void DlgSettingsRender::onParamChanged(const char *sReason)
{
    if (!Active || !sReason)
        return;
    const long mode = RenderParams::getSync();
    if (boost::equals(sReason, "Sync")) {
        if (synced.Sync == mode)
            return;
        synced.Sync = mode;
        if (mode == 0)
            return;
        // A new scope: every setting as it stands, but the shading model.
        synced.OutputTransform = RenderParams::getOutputTransform();
        setViewProperty<App::PropertyEnumeration>(mode, "Render_OutputTransform", synced.OutputTransform);
        synced.Exposure = RenderParams::getExposure();
        setViewProperty<App::PropertyFloat>(mode, "Render_Exposure", synced.Exposure);
        synced.EdgeLines = RenderParams::getEdgeLines();
        setViewProperty<App::PropertyBool>(mode, "Render_EdgeLines", synced.EdgeLines);
        synced.TemporalAccum = RenderParams::getTemporalAccum();
        setViewProperty<App::PropertyBool>(mode, "Render_TemporalAccum", synced.TemporalAccum);
        synced.TemporalAccumSamples = RenderParams::getTemporalAccumSamples();
        setViewProperty<App::PropertyInteger>(mode, "Render_TemporalAccumSamples", synced.TemporalAccumSamples);
        synced.CoarseTessellation = RenderParams::getCoarseTessellation();
        setViewProperty<App::PropertyInteger>(mode, "Render_CoarseTessellation", synced.CoarseTessellation);
        synced.LevelTolerance = RenderParams::getLevelTolerance();
        setViewProperty<App::PropertyFloat>(mode, "Render_LevelTolerance", synced.LevelTolerance);
        synced.AO = RenderParams::getAO();
        setViewProperty<App::PropertyBool>(mode, "Render_AO", synced.AO);
        synced.AOMethod = RenderParams::getAOMethod();
        setViewProperty<App::PropertyEnumeration>(mode, "Render_AOMethod", synced.AOMethod);
        synced.AOSlices = RenderParams::getAOSlices();
        setViewProperty<App::PropertyInteger>(mode, "Render_AOSlices", synced.AOSlices);
        synced.AOSteps = RenderParams::getAOSteps();
        setViewProperty<App::PropertyInteger>(mode, "Render_AOSteps", synced.AOSteps);
        synced.AORadius = RenderParams::getAORadius();
        setViewProperty<App::PropertyFloat>(mode, "Render_AORadius", synced.AORadius);
        synced.AOIntensity = RenderParams::getAOIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_AOIntensity", synced.AOIntensity);
        synced.PBRMetallic = RenderParams::getPBRMetallic();
        setViewProperty<App::PropertyFloat>(mode, "Render_PBRMetallic", synced.PBRMetallic);
        synced.PBRRoughness = RenderParams::getPBRRoughness();
        setViewProperty<App::PropertyFloat>(mode, "Render_PBRRoughness", synced.PBRRoughness);
        synced.PBRFromSpecular = RenderParams::getPBRFromSpecular();
        setViewProperty<App::PropertyBool>(mode, "Render_PBRFromSpecular", synced.PBRFromSpecular);
        synced.PlainPartLook = RenderParams::getPlainPartLook();
        setViewProperty<App::PropertyBool>(mode, "Render_PlainPartLook", synced.PlainPartLook);
        synced.ShininessMapping = RenderParams::getShininessMapping();
        setViewProperty<App::PropertyEnumeration>(mode, "Render_ShininessMapping", synced.ShininessMapping);
        synced.PBREnvIntensity = RenderParams::getPBREnvIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_PBREnvIntensity", synced.PBREnvIntensity);
        synced.BumpScale = RenderParams::getBumpScale();
        setViewProperty<App::PropertyFloat>(mode, "Render_BumpScale", synced.BumpScale);
        synced.Parallax = RenderParams::getParallax();
        setViewProperty<App::PropertyBool>(mode, "Render_Parallax", synced.Parallax);
        synced.Volumetric = RenderParams::getVolumetric();
        setViewProperty<App::PropertyBool>(mode, "Render_Volumetric", synced.Volumetric);
        synced.VolumetricIntensity = RenderParams::getVolumetricIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_VolumetricIntensity", synced.VolumetricIntensity);
        synced.VolumetricDensity = RenderParams::getVolumetricDensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_VolumetricDensity", synced.VolumetricDensity);
        synced.Caustics = RenderParams::getCaustics();
        setViewProperty<App::PropertyBool>(mode, "Render_Caustics", synced.Caustics);
        synced.CausticsIntensity = RenderParams::getCausticsIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_CausticsIntensity", synced.CausticsIntensity);
        synced.CausticsScale = RenderParams::getCausticsScale();
        setViewProperty<App::PropertyFloat>(mode, "Render_CausticsScale", synced.CausticsScale);
        synced.CausticsSpeed = RenderParams::getCausticsSpeed();
        setViewProperty<App::PropertyFloat>(mode, "Render_CausticsSpeed", synced.CausticsSpeed);
        synced.WaterSurface = RenderParams::getWaterSurface();
        setViewProperty<App::PropertyBool>(mode, "Render_WaterSurface", synced.WaterSurface);
        synced.WaterWaveStrength = RenderParams::getWaterWaveStrength();
        setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveStrength", synced.WaterWaveStrength);
        synced.WaterWaveScale = RenderParams::getWaterWaveScale();
        setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveScale", synced.WaterWaveScale);
        synced.WaterWaveSpeed = RenderParams::getWaterWaveSpeed();
        setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveSpeed", synced.WaterWaveSpeed);
        synced.Bloom = RenderParams::getBloom();
        setViewProperty<App::PropertyBool>(mode, "Render_Bloom", synced.Bloom);
        synced.BloomThreshold = RenderParams::getBloomThreshold();
        setViewProperty<App::PropertyFloat>(mode, "Render_BloomThreshold", synced.BloomThreshold);
        synced.BloomIntensity = RenderParams::getBloomIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_BloomIntensity", synced.BloomIntensity);
        synced.BloomRadius = RenderParams::getBloomRadius();
        setViewProperty<App::PropertyFloat>(mode, "Render_BloomRadius", synced.BloomRadius);
        synced.SunDisc = RenderParams::getSunDisc();
        setViewProperty<App::PropertyBool>(mode, "Render_SunDisc", synced.SunDisc);
        synced.SunDiscSize = RenderParams::getSunDiscSize();
        setViewProperty<App::PropertyFloat>(mode, "Render_SunDiscSize", synced.SunDiscSize);
        synced.GroundReflection = RenderParams::getGroundReflection();
        setViewProperty<App::PropertyBool>(mode, "Render_GroundReflection", synced.GroundReflection);
        synced.GroundReflectionIntensity = RenderParams::getGroundReflectionIntensity();
        setViewProperty<App::PropertyFloat>(mode, "Render_GroundReflectionIntensity", synced.GroundReflectionIntensity);
        synced.GroundReflectionIntensityClassic = RenderParams::getGroundReflectionIntensityClassic();
        setViewProperty<App::PropertyFloat>(mode, "Render_GroundReflectionIntensityClassic", synced.GroundReflectionIntensityClassic);
        synced.CyclesSamples = RenderParams::getCyclesSamples();
        setViewProperty<App::PropertyInteger>(mode, "Cycles_Samples", synced.CyclesSamples);
        synced.CyclesTimeLimit = RenderParams::getCyclesTimeLimit();
        setViewProperty<App::PropertyFloat>(mode, "Cycles_TimeLimit", synced.CyclesTimeLimit);
        synced.CyclesDenoise = RenderParams::getCyclesDenoise();
        setViewProperty<App::PropertyBool>(mode, "Cycles_Denoise", synced.CyclesDenoise);
        synced.CyclesPixelSize = RenderParams::getCyclesPixelSize();
        setViewProperty<App::PropertyInteger>(mode, "Cycles_PixelSize", synced.CyclesPixelSize);
        return;
    }
    if (boost::equals(sReason, "OutputTransform")) {
        if (synced.OutputTransform == RenderParams::getOutputTransform())
            return;
        synced.OutputTransform = RenderParams::getOutputTransform();
        if (mode != 0)
            setViewProperty<App::PropertyEnumeration>(mode, "Render_OutputTransform", synced.OutputTransform);
        return;
    }
    if (boost::equals(sReason, "Exposure")) {
        if (synced.Exposure == RenderParams::getExposure())
            return;
        synced.Exposure = RenderParams::getExposure();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_Exposure", synced.Exposure);
        return;
    }
    if (boost::equals(sReason, "EdgeLines")) {
        if (synced.EdgeLines == RenderParams::getEdgeLines())
            return;
        synced.EdgeLines = RenderParams::getEdgeLines();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_EdgeLines", synced.EdgeLines);
        return;
    }
    if (boost::equals(sReason, "TemporalAccum")) {
        if (synced.TemporalAccum == RenderParams::getTemporalAccum())
            return;
        synced.TemporalAccum = RenderParams::getTemporalAccum();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_TemporalAccum", synced.TemporalAccum);
        return;
    }
    if (boost::equals(sReason, "TemporalAccumSamples")) {
        if (synced.TemporalAccumSamples == RenderParams::getTemporalAccumSamples())
            return;
        synced.TemporalAccumSamples = RenderParams::getTemporalAccumSamples();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Render_TemporalAccumSamples", synced.TemporalAccumSamples);
        return;
    }
    if (boost::equals(sReason, "CoarseTessellation")) {
        if (synced.CoarseTessellation == RenderParams::getCoarseTessellation())
            return;
        synced.CoarseTessellation = RenderParams::getCoarseTessellation();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Render_CoarseTessellation", synced.CoarseTessellation);
        return;
    }
    if (boost::equals(sReason, "LevelTolerance")) {
        if (synced.LevelTolerance == RenderParams::getLevelTolerance())
            return;
        synced.LevelTolerance = RenderParams::getLevelTolerance();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_LevelTolerance", synced.LevelTolerance);
        return;
    }
    if (boost::equals(sReason, "AO")) {
        if (synced.AO == RenderParams::getAO())
            return;
        synced.AO = RenderParams::getAO();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_AO", synced.AO);
        return;
    }
    if (boost::equals(sReason, "AOMethod")) {
        if (synced.AOMethod == RenderParams::getAOMethod())
            return;
        synced.AOMethod = RenderParams::getAOMethod();
        if (mode != 0)
            setViewProperty<App::PropertyEnumeration>(mode, "Render_AOMethod", synced.AOMethod);
        return;
    }
    if (boost::equals(sReason, "AOSlices")) {
        if (synced.AOSlices == RenderParams::getAOSlices())
            return;
        synced.AOSlices = RenderParams::getAOSlices();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Render_AOSlices", synced.AOSlices);
        return;
    }
    if (boost::equals(sReason, "AOSteps")) {
        if (synced.AOSteps == RenderParams::getAOSteps())
            return;
        synced.AOSteps = RenderParams::getAOSteps();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Render_AOSteps", synced.AOSteps);
        return;
    }
    if (boost::equals(sReason, "AORadius")) {
        if (synced.AORadius == RenderParams::getAORadius())
            return;
        synced.AORadius = RenderParams::getAORadius();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_AORadius", synced.AORadius);
        return;
    }
    if (boost::equals(sReason, "AOIntensity")) {
        if (synced.AOIntensity == RenderParams::getAOIntensity())
            return;
        synced.AOIntensity = RenderParams::getAOIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_AOIntensity", synced.AOIntensity);
        return;
    }
    if (boost::equals(sReason, "PBR")) {
        if (synced.PBR == RenderParams::getPBR())
            return;
        synced.PBR = RenderParams::getPBR();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_PBR", synced.PBR);
        return;
    }
    if (boost::equals(sReason, "PBRMetallic")) {
        if (synced.PBRMetallic == RenderParams::getPBRMetallic())
            return;
        synced.PBRMetallic = RenderParams::getPBRMetallic();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_PBRMetallic", synced.PBRMetallic);
        return;
    }
    if (boost::equals(sReason, "PBRRoughness")) {
        if (synced.PBRRoughness == RenderParams::getPBRRoughness())
            return;
        synced.PBRRoughness = RenderParams::getPBRRoughness();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_PBRRoughness", synced.PBRRoughness);
        return;
    }
    if (boost::equals(sReason, "PBRFromSpecular")) {
        if (synced.PBRFromSpecular == RenderParams::getPBRFromSpecular())
            return;
        synced.PBRFromSpecular = RenderParams::getPBRFromSpecular();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_PBRFromSpecular", synced.PBRFromSpecular);
        return;
    }
    if (boost::equals(sReason, "PlainPartLook")) {
        if (synced.PlainPartLook == RenderParams::getPlainPartLook())
            return;
        synced.PlainPartLook = RenderParams::getPlainPartLook();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_PlainPartLook", synced.PlainPartLook);
        return;
    }
    if (boost::equals(sReason, "ShininessMapping")) {
        if (synced.ShininessMapping == RenderParams::getShininessMapping())
            return;
        synced.ShininessMapping = RenderParams::getShininessMapping();
        if (mode != 0)
            setViewProperty<App::PropertyEnumeration>(mode, "Render_ShininessMapping", synced.ShininessMapping);
        return;
    }
    if (boost::equals(sReason, "PBREnvIntensity")) {
        if (synced.PBREnvIntensity == RenderParams::getPBREnvIntensity())
            return;
        synced.PBREnvIntensity = RenderParams::getPBREnvIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_PBREnvIntensity", synced.PBREnvIntensity);
        return;
    }
    if (boost::equals(sReason, "BumpScale")) {
        if (synced.BumpScale == RenderParams::getBumpScale())
            return;
        synced.BumpScale = RenderParams::getBumpScale();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_BumpScale", synced.BumpScale);
        return;
    }
    if (boost::equals(sReason, "Parallax")) {
        if (synced.Parallax == RenderParams::getParallax())
            return;
        synced.Parallax = RenderParams::getParallax();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_Parallax", synced.Parallax);
        return;
    }
    if (boost::equals(sReason, "Volumetric")) {
        if (synced.Volumetric == RenderParams::getVolumetric())
            return;
        synced.Volumetric = RenderParams::getVolumetric();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_Volumetric", synced.Volumetric);
        return;
    }
    if (boost::equals(sReason, "VolumetricIntensity")) {
        if (synced.VolumetricIntensity == RenderParams::getVolumetricIntensity())
            return;
        synced.VolumetricIntensity = RenderParams::getVolumetricIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_VolumetricIntensity", synced.VolumetricIntensity);
        return;
    }
    if (boost::equals(sReason, "VolumetricDensity")) {
        if (synced.VolumetricDensity == RenderParams::getVolumetricDensity())
            return;
        synced.VolumetricDensity = RenderParams::getVolumetricDensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_VolumetricDensity", synced.VolumetricDensity);
        return;
    }
    if (boost::equals(sReason, "Caustics")) {
        if (synced.Caustics == RenderParams::getCaustics())
            return;
        synced.Caustics = RenderParams::getCaustics();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_Caustics", synced.Caustics);
        return;
    }
    if (boost::equals(sReason, "CausticsIntensity")) {
        if (synced.CausticsIntensity == RenderParams::getCausticsIntensity())
            return;
        synced.CausticsIntensity = RenderParams::getCausticsIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_CausticsIntensity", synced.CausticsIntensity);
        return;
    }
    if (boost::equals(sReason, "CausticsScale")) {
        if (synced.CausticsScale == RenderParams::getCausticsScale())
            return;
        synced.CausticsScale = RenderParams::getCausticsScale();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_CausticsScale", synced.CausticsScale);
        return;
    }
    if (boost::equals(sReason, "CausticsSpeed")) {
        if (synced.CausticsSpeed == RenderParams::getCausticsSpeed())
            return;
        synced.CausticsSpeed = RenderParams::getCausticsSpeed();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_CausticsSpeed", synced.CausticsSpeed);
        return;
    }
    if (boost::equals(sReason, "WaterSurface")) {
        if (synced.WaterSurface == RenderParams::getWaterSurface())
            return;
        synced.WaterSurface = RenderParams::getWaterSurface();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_WaterSurface", synced.WaterSurface);
        return;
    }
    if (boost::equals(sReason, "WaterWaveStrength")) {
        if (synced.WaterWaveStrength == RenderParams::getWaterWaveStrength())
            return;
        synced.WaterWaveStrength = RenderParams::getWaterWaveStrength();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveStrength", synced.WaterWaveStrength);
        return;
    }
    if (boost::equals(sReason, "WaterWaveScale")) {
        if (synced.WaterWaveScale == RenderParams::getWaterWaveScale())
            return;
        synced.WaterWaveScale = RenderParams::getWaterWaveScale();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveScale", synced.WaterWaveScale);
        return;
    }
    if (boost::equals(sReason, "WaterWaveSpeed")) {
        if (synced.WaterWaveSpeed == RenderParams::getWaterWaveSpeed())
            return;
        synced.WaterWaveSpeed = RenderParams::getWaterWaveSpeed();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_WaterWaveSpeed", synced.WaterWaveSpeed);
        return;
    }
    if (boost::equals(sReason, "Bloom")) {
        if (synced.Bloom == RenderParams::getBloom())
            return;
        synced.Bloom = RenderParams::getBloom();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_Bloom", synced.Bloom);
        return;
    }
    if (boost::equals(sReason, "BloomThreshold")) {
        if (synced.BloomThreshold == RenderParams::getBloomThreshold())
            return;
        synced.BloomThreshold = RenderParams::getBloomThreshold();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_BloomThreshold", synced.BloomThreshold);
        return;
    }
    if (boost::equals(sReason, "BloomIntensity")) {
        if (synced.BloomIntensity == RenderParams::getBloomIntensity())
            return;
        synced.BloomIntensity = RenderParams::getBloomIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_BloomIntensity", synced.BloomIntensity);
        return;
    }
    if (boost::equals(sReason, "BloomRadius")) {
        if (synced.BloomRadius == RenderParams::getBloomRadius())
            return;
        synced.BloomRadius = RenderParams::getBloomRadius();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_BloomRadius", synced.BloomRadius);
        return;
    }
    if (boost::equals(sReason, "SunDisc")) {
        if (synced.SunDisc == RenderParams::getSunDisc())
            return;
        synced.SunDisc = RenderParams::getSunDisc();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_SunDisc", synced.SunDisc);
        return;
    }
    if (boost::equals(sReason, "SunDiscSize")) {
        if (synced.SunDiscSize == RenderParams::getSunDiscSize())
            return;
        synced.SunDiscSize = RenderParams::getSunDiscSize();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_SunDiscSize", synced.SunDiscSize);
        return;
    }
    if (boost::equals(sReason, "GroundReflection")) {
        if (synced.GroundReflection == RenderParams::getGroundReflection())
            return;
        synced.GroundReflection = RenderParams::getGroundReflection();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Render_GroundReflection", synced.GroundReflection);
        return;
    }
    if (boost::equals(sReason, "GroundReflectionIntensity")) {
        if (synced.GroundReflectionIntensity == RenderParams::getGroundReflectionIntensity())
            return;
        synced.GroundReflectionIntensity = RenderParams::getGroundReflectionIntensity();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_GroundReflectionIntensity", synced.GroundReflectionIntensity);
        return;
    }
    if (boost::equals(sReason, "GroundReflectionIntensityClassic")) {
        if (synced.GroundReflectionIntensityClassic == RenderParams::getGroundReflectionIntensityClassic())
            return;
        synced.GroundReflectionIntensityClassic = RenderParams::getGroundReflectionIntensityClassic();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Render_GroundReflectionIntensityClassic", synced.GroundReflectionIntensityClassic);
        return;
    }
    if (boost::equals(sReason, "CyclesSamples")) {
        if (synced.CyclesSamples == RenderParams::getCyclesSamples())
            return;
        synced.CyclesSamples = RenderParams::getCyclesSamples();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Cycles_Samples", synced.CyclesSamples);
        return;
    }
    if (boost::equals(sReason, "CyclesTimeLimit")) {
        if (synced.CyclesTimeLimit == RenderParams::getCyclesTimeLimit())
            return;
        synced.CyclesTimeLimit = RenderParams::getCyclesTimeLimit();
        if (mode != 0)
            setViewProperty<App::PropertyFloat>(mode, "Cycles_TimeLimit", synced.CyclesTimeLimit);
        return;
    }
    if (boost::equals(sReason, "CyclesDenoise")) {
        if (synced.CyclesDenoise == RenderParams::getCyclesDenoise())
            return;
        synced.CyclesDenoise = RenderParams::getCyclesDenoise();
        if (mode != 0)
            setViewProperty<App::PropertyBool>(mode, "Cycles_Denoise", synced.CyclesDenoise);
        return;
    }
    if (boost::equals(sReason, "CyclesPixelSize")) {
        if (synced.CyclesPixelSize == RenderParams::getCyclesPixelSize())
            return;
        synced.CyclesPixelSize = RenderParams::getCyclesPixelSize();
        if (mode != 0)
            setViewProperty<App::PropertyInteger>(mode, "Cycles_PixelSize", synced.CyclesPixelSize);
        return;
    }
}
//[[[end]]]
