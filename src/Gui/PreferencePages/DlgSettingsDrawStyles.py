# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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
'''Auto code generator for preference page of display styles
'''
import sys
import cog
from os import sys, path

# import Tools/params_utils.py
sys.path.append(path.join(path.dirname(
    path.dirname(path.dirname(path.abspath(__file__)))), 'Tools'))
import params_utils
from params_utils import auto_comment

sys.path.append(path.join(path.dirname(
    path.dirname(path.dirname(path.abspath(__file__)))), 'Gui'))
import ViewParams

Title = 'Display styles'
NameSpace = 'Gui'
ClassName = 'DlgSettingsDrawStyles'
ClassDoc = 'Preference dialog for various draw styles related settings'
UserInit = 'snapshot();' + chr(10) + '    Active = true;'
UserFini = 'Active = false;'

_ViewParams = { param.name : param for param in ViewParams.Params }

HiddenLineParams = ('Hidden Lines', [_ViewParams[name] for name in (
        'HiddenLineSync',
        'HiddenLineFaceColor',
        'HiddenLineColor',
        'HiddenLineBackground',
        'HiddenLineShaded',
        'HiddenLineShowOutline',
        'HiddenLinePerFaceOutline',
        'HiddenLineSceneOutline',
        'HiddenLineOutlineWidth',
        'HiddenLineHideFace',
        'HiddenLineHideSeam',
        'HiddenLineHideVertex',
        'HiddenLineTransparency',
        'HiddenLineWidth',
        'HiddenLinePointSize',
    )],

    'HiddenLine',
)

# No UpdateGround, DisplayMode, BoundBoxScale, MaxDistance or
# TransparentShadow: those configured the Coin SoShadowGroup and its
# light camera, which went with the Shadow draw style
# (docs/CoinRetirement.md stage 4e). The keys stay in ViewParams --
# ShadowDisplayMode is still what a pre-4d document's migration reads as
# its default display style -- but a preference nothing acts on does not
# belong on a page. Nor SpotLight, LightColor or LightIntensity: the
# light's are RenderParams LightSpot/LightColor/LightIntensity (the Render
# page), and nothing read these three after the rename (1175430921), so
# they are gone from ViewParams as well; a config that still carries them
# keeps them as keys nothing reads. The rest of this section is the
# renderer's defaults for the RenderShadow_* view properties, and moves to
# the renderer's own page when the global keys follow (the stage after 4e).
ShadowParams = ('Shadow', [_ViewParams[name] for name in (
        'ShadowSync',
        'ShadowShowGround',
        'ShadowGroundBackFaceCull',
        'ShadowGroundColor',
        'ShadowGroundScale',
        'ShadowGroundTransparency',
        'ShadowGroundTexture',
        'ShadowGroundTextureSize',
        'ShadowGroundBumpMap',
        'ShadowGroundShading',
        'ShadowPrecision',
        'ShadowSmoothBorder',
        'ShadowSpreadSize',
        'ShadowSpreadSampleSize',
        'ShadowEpsilon',
        'ShadowThreshold',
    )],

    'Shadow'
)

# The view property each Shadow setting is synchronized into (ShadowSync).
# The Shadow_* view properties went with the draw style (1175430921): the
# ground and the map's own knobs are RenderShadow_* now, seeded from these
# same keys (Gui::materializeShadowRenderParams()), so a sync writes those
# -- _shadowPropertyMap in View3DInventorViewer.cpp is the rename. The
# light (Render_LightSpot/LightColor/LightIntensity) is the Render page's.
ShadowViewProperties = {
    'ShowGround': 'RenderShadow_ShowGround',
    'GroundBackFaceCull': 'RenderShadow_GroundBackFaceCull',
    'GroundColor': 'RenderShadow_GroundColor',
    'GroundScale': 'RenderShadow_GroundSizeScale',
    'GroundTransparency': 'RenderShadow_GroundTransparency',
    'GroundTexture': 'RenderShadow_GroundTexture',
    'GroundTextureSize': 'RenderShadow_GroundTextureSize',
    'GroundBumpMap': 'RenderShadow_GroundBumpMap',
    'GroundShading': 'RenderShadow_GroundShading',
    'Precision': 'RenderShadow_Precision',
    'SmoothBorder': 'RenderShadow_SmoothBorder',
    'SpreadSize': 'RenderShadow_SpreadSize',
    'SpreadSampleSize': 'RenderShadow_SpreadSampleSize',
    'Epsilon': 'RenderShadow_Epsilon',
    'Threshold': 'RenderShadow_Threshold',
}

ParamGroup = (
    ('General', [_ViewParams[name] for name in (
        'DefaultDrawStyle',
        'ForceSolidSingleSideLighting',
    )]),

    ('Selection', [_ViewParams[name] for name in (
        'TransparencyOnTop',
        'SelectionLineThicken',
        'SelectionLineMaxWidth',
        'SelectionPointScale',
        'SelectionPointMaxSize',
        'SelectionLinePattern',
        'SelectionLinePatternScale',
        'SelectionHiddenLineWidth',
        'OutlineThicken',
    )]),

    ('Datums', [_ViewParams[name] for name in (
        'DatumScreenSize',
        'DatumScale',
        'DatumPlaneSize',
        'DatumLineSize',
        'DatumTemporaryScaleFactor',
        'DatumShowThrough',
    )]),

    HiddenLineParams[:2],
    ShadowParams[:2],
)

def declare_begin():
    params_utils.preference_dialog_declare_begin(sys.modules[__name__])

def sync_sections():
    """(prefix, [(param, view property name)]) of each section with a
    Synchronize: the settings it applies to the views, in the page's order."""
    out = []
    for params, prefix in (HiddenLineParams[1:], ShadowParams[1:]):
        synced = []
        for param in params[1:]:
            param_name = param.name[len(prefix):]
            if prefix == 'Shadow':
                prop_name = ShadowViewProperties.get(param_name)
                if not prop_name:
                    continue
            else:
                prop_name = f'{prefix}_{param_name}'
            synced.append((param, prop_name))
        out.append((prefix, synced))
    return out


def declare_end():
    # The settings as last applied: the dialog's OK writes every setting,
    # changed or not, and only a change may reach a view (onParamChanged()).
    cog.out(f"""
{auto_comment()}
private:
    struct Synced {{""")
    for prefix, synced in sync_sections():
        cog.out(f"""
        long {prefix}Sync;""")
        for param, _ in synced:
            cog.out(f"""
        {param.C_Type} {param.name};""")
    cog.out(f"""
    }};
    static Synced synced;
    static void snapshot();
""")
    params_utils.preference_dialog_declare_end(sys.modules[__name__])

def define_begin():
    params_utils.preference_dialog_define(sys.modules[__name__])
    cog.out(f'''
{auto_comment()}
bool DlgSettingsDrawStyles::Active;
''')

def define_end():
    cog.out(f'''
{auto_comment()}
DlgSettingsDrawStyles::Synced DlgSettingsDrawStyles::synced;

{auto_comment()}
void DlgSettingsDrawStyles::snapshot()
{{''')
    for prefix, synced in sync_sections():
        cog.out(f'''
    synced.{prefix}Sync = ViewParams::get{prefix}Sync();''')
        for param, _ in synced:
            cog.out(f'''
    synced.{param.name} = ViewParams::get{param.name}();''')
    cog.out(f'''
}}

{auto_comment()}
void DlgSettingsDrawStyles::onParamChanged(const char *sReason)
{{
    // Only a change reaches a view: OK writes every setting of the dialog,
    // and the observer hears each write. A section's Synchronize changed
    // applies all its settings to the views it now names.
    if (!Active || !sReason)
        return;
''')
    for j, (prefix, synced) in enumerate(sync_sections()):
        cog.out(f'''
    {'else ' if j else ''}if (boost::starts_with(sReason, "{prefix}")) {{
        const long mode = ViewParams::get{prefix}Sync();
        if (boost::equals(sReason, "{prefix}Sync")) {{
            if (synced.{prefix}Sync == mode)
                return;
            synced.{prefix}Sync = mode;
            if (mode == 0)
                return;''')
        for param, prop_name in synced:
            cog.out(f'''
            synced.{param.name} = ViewParams::get{param.name}();
            setViewProperty<{param.PropertyType}>(mode, "{prop_name}", synced.{param.name});''')
        cog.out(f'''
            return;
        }}''')
        for param, prop_name in synced:
            cog.out(f'''
        if (boost::equals(sReason, "{param.name}")) {{
            if (synced.{param.name} == ViewParams::get{param.name}())
                return;
            synced.{param.name} = ViewParams::get{param.name}();
            if (mode != 0)
                setViewProperty<{param.PropertyType}>(mode, "{prop_name}", synced.{param.name});
            return;
        }}''')
        cog.out(f'''
    }}''')
    cog.out(f'''
}}
''')
