# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************
'''Auto code generator for preference page of Display/Render engine
'''
import cog, sys
from os import sys, path

# import Tools/params_utils.py
sys.path.append(path.join(path.dirname(
    path.dirname(path.dirname(path.abspath(__file__)))), 'Tools'))
import params_utils
from params_utils import auto_comment

sys.path.append(path.join(path.dirname(
    path.dirname(path.dirname(path.abspath(__file__)))), 'Gui'))
import RenderParams

Title = 'Render engine'
NameSpace = 'Gui'
ClassName = 'DlgSettingsRender'
ClassDoc = 'Preference dialog for the experimental render engine settings'
UserInit = 'snapshot();\n    Active = true;'
UserFini = 'Active = false;'

_RenderParams = { param.name : param for param in RenderParams.Params }


class InUseLabel:
    '''What draws the open 3D views now, under "Renderer type": no setting
    but a text, kept up by Gui::RenderInfo (register 838).

    A row of its own, wrapped at the width the settings above and below give
    the group: a device's name can be longer than the page is wide, and
    beside the list it stretched every row of the group.'''

    header_file = ['Gui/RenderInfo.h']

    def declare_widget(self):
        cog.out(f"""
    QLabel *labelInUse = nullptr;""")

    def init_widget(self, _row, _group_name):
        cog.out(f"""

    {auto_comment()}
    labelInUse = new QLabel(this);
    labelInUse->setObjectName(QStringLiteral("labelInUse"));
    labelInUse->setTextInteractionFlags(Qt::TextSelectableByMouse);
    labelInUse->setWordWrap(true);
    labelInUse->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layoutRow->addWidget(labelInUse);
    Gui::RenderInfo::follow(labelInUse);""")

    def retranslate(self):
        pass  # the text and its tool tip are Gui::RenderInfo's

    def widget_save(self):
        pass

    def widget_restore(self):
        pass


ParamGroup = (
    ('General', [
        _RenderParams['Sync'],
        _RenderParams['Type'],
        InUseLabel(),
        _RenderParams['OutputTransform'],
        _RenderParams['Exposure'],
        _RenderParams['EdgeLines'],
    ]),

    ('Idle refinement', [_RenderParams[name] for name in (
        'TemporalAccum',
        'TemporalAccumSamples',
    )]),

    ('Scene streaming', [_RenderParams[name] for name in (
        'CoarseTessellation',
        'LevelTolerance',
        'LevelThreads',
        'LevelMemoryFloorMB',
        'GpuMemoryBudgetMB',
    )]),

    ('Ambient occlusion', [_RenderParams[name] for name in (
        'AO',
        'AOMethod',
        'AOSlices',
        'AOSteps',
        'AORadius',
        'AOIntensity',
    )]),

    ('Physically based shading', [_RenderParams[name] for name in (
        'PBR',
        'PBRMetallic',
        'PBRRoughness',
        'PBRFromSpecular',
        'PlainPartLook',
        'ShininessMapping',
        'PBREnvIntensity',
    )]),

    ('Bump mapping', [_RenderParams[name] for name in (
        'BumpScale',
        'Parallax',
    )]),

    ('Volumetric lighting', [_RenderParams[name] for name in (
        'Volumetric',
        'VolumetricIntensity',
        'VolumetricDensity',
        'Caustics',
        'CausticsIntensity',
        'CausticsScale',
        'CausticsSpeed',
    )]),

    ('Water surface', [_RenderParams[name] for name in (
        'WaterSurface',
        'WaterWaveStrength',
        'WaterWaveScale',
        'WaterWaveSpeed',
    )]),

    ('Bloom', [_RenderParams[name] for name in (
        'Bloom',
        'BloomThreshold',
        'BloomIntensity',
        'BloomRadius',
    )]),

    ('Scene light extras', [_RenderParams[name] for name in (
        'SunDisc',
        'SunDiscSize',
    )]),

    ('Ground reflection', [_RenderParams[name] for name in (
        'GroundReflection',
        'GroundReflectionIntensity',
        'GroundReflectionIntensityClassic',
    )]),

    ('External shading (Cycles)', [_RenderParams[name] for name in (
        'CyclesDevice',
        'CyclesSamples',
        'CyclesTimeLimit',
        'CyclesDenoise',
        'CyclesPixelSize',
        'CyclesMaxStreams',
    )]),
)

# Synchronize (RenderParams Sync): the view property each setting on this
# page is applied to, as the Draw Styles page's Shadow and Hidden Lines
# sections do. A setting is here when a 3D view carries a property of its
# own for it (Gui::initRenderProperties()), which outranks the setting
# from then on; the type is the parameter's unless named.
SyncExceptions = {
    # Enumerations, made by hand in initRenderProperties(); the setting is
    # the index.
    'OutputTransform': ('Render_OutputTransform', 'App::PropertyEnumeration'),
    'AOMethod': ('Render_AOMethod', 'App::PropertyEnumeration'),
    'ShininessMapping': ('Render_ShininessMapping', 'App::PropertyEnumeration'),
    # The Cycles options live in their own group, "Cycles", and drop the
    # prefix (_cyclesParam()).
    'CyclesSamples': ('Cycles_Samples', None),
    'CyclesTimeLimit': ('Cycles_TimeLimit', None),
    'CyclesDenoise': ('Cycles_Denoise', None),
    'CyclesPixelSize': ('Cycles_PixelSize', None),
}

# On the page and not synchronized, each for its reason.
SyncLeftOut = {
    # The page's own scope.
    'Sync',
    # Which engine draws, for every view at once (RenderParams::
    # onRenderParamChanged() already applies it to all of them).
    'Type',
    # What the machine affords, for the whole program; no view has them.
    'LevelThreads', 'LevelMemoryFloorMB', 'GpuMemoryBudgetMB',
    # The Cycles device is stored by name and mapped onto each machine's own
    # list (remapCyclesDeviceProperty()); the served-session count is the
    # server's, not a view's.
    'CyclesDevice', 'CyclesMaxStreams',
}

# Applied when the setting itself changes, but not pushed to a new scope
# when Synchronize changes. Render_PBR is the hidden facade over the view's
# ShadingType: written true it selects Realistic, written false it turns a
# Realistic view Classic (View3DInventor::onChanged). Pushed with the rest,
# a change of scope would move matcap and external views to Realistic, or
# realistic ones to Classic, though nobody asked for a shading model.
SyncOnlyWhenChanged = {'PBR'}


def sync_params():
    """(param, property name, property type) of every synchronized setting,
    in the page's order."""
    out = []
    for _, params in ParamGroup:
        for param in params:
            if isinstance(param, InUseLabel) or param.name in SyncLeftOut:
                continue
            prop, ptype = SyncExceptions.get(param.name, (None, None))
            out.append((param, prop or f'Render_{param.name}', ptype or param.PropertyType))
    return out


def declare():
    params_utils.preference_dialog_declare_begin(sys.modules[__name__])
    cog.out(f"""
{auto_comment()}
public:
    /// Synchronize: apply a changed setting to the views it names
    /// (RenderParams::onRenderParamChanged() calls it).
    static void onParamChanged(const char *sReason);

private:
    /// The page's settings as last applied, so that only a change is: the
    /// dialog's OK writes every setting, changed or not.
    struct Synced {{""")
    cog.out(f"""
        long Sync;""")
    for param, _, _ in sync_params():
        cog.out(f"""
        {param.C_Type} {param.name};""")
    cog.out(f"""
    }};
    static Synced synced;
    static bool Active;
    static void snapshot();
""")
    params_utils.preference_dialog_declare_end(sys.modules[__name__])


def define():
    params_utils.preference_dialog_define(sys.modules[__name__])
    cog.out(f"""
{auto_comment()}
DlgSettingsRender::Synced DlgSettingsRender::synced;
bool DlgSettingsRender::Active;

{auto_comment()}
void DlgSettingsRender::snapshot()
{{
    synced.Sync = RenderParams::getSync();""")
    for param, _, _ in sync_params():
        cog.out(f"""
    synced.{param.name} = RenderParams::get{param.name}();""")
    cog.out(f"""
}}

{auto_comment()}
void DlgSettingsRender::onParamChanged(const char *sReason)
{{
    if (!Active || !sReason)
        return;
    const long mode = RenderParams::getSync();
    if (boost::equals(sReason, "Sync")) {{
        if (synced.Sync == mode)
            return;
        synced.Sync = mode;
        if (mode == 0)
            return;
        // A new scope: every setting as it stands, but the shading model.""")
    for param, prop, ptype in sync_params():
        if param.name in SyncOnlyWhenChanged:
            continue
        cog.out(f"""
        synced.{param.name} = RenderParams::get{param.name}();
        setViewProperty<{ptype}>(mode, "{prop}", synced.{param.name});""")
    cog.out(f"""
        return;
    }}""")
    for param, prop, ptype in sync_params():
        cog.out(f"""
    if (boost::equals(sReason, "{param.name}")) {{
        if (synced.{param.name} == RenderParams::get{param.name}())
            return;
        synced.{param.name} = RenderParams::get{param.name}();
        if (mode != 0)
            setViewProperty<{ptype}>(mode, "{prop}", synced.{param.name});
        return;
    }}""")
    cog.out(f"""
}}
""")
