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
'''Auto code generator for what the PMI workbench remembers of the user's
way of working, in Preferences/Mod/PMI.

Generated at build time: the class is written into the build tree by
generate_from_cog() (src/Mod/PMI/Gui/CMakeLists.txt) out of
PMIGuiParams.cog.h and PMIGuiParams.cog.cpp, and nothing generated is
committed.
'''
import os
import sys

sys.path.append(os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    'Tools'))
import params_utils

from params_utils import ParamFloat

NameSpace = 'PMIGui'
ClassName = 'PMIGuiParams'
ParamPath = 'User parameter:BaseApp/Preferences/Mod/PMI'
ClassDoc = 'Convenient class to obtain what the PMI workbench remembers'

Params = [
    # The size the user last gave an annotation in its panel (register 974):
    # the next ones are made with it, in every document and after a restart
    ParamFloat('TextHeight', 3.5,
        title='Text height of new annotations',
        doc="mm, the height of a capital letter, in the model's own size. New "
            "dimensions, notes, datums and tolerances are made with it. It "
            "follows you: a text height you set in an annotation's panel and "
            "accept is kept here for the next ones. Annotations already made "
            "keep theirs."),
]


def declare():
    params_utils.declare_begin(sys.modules[__name__])
    params_utils.declare_end(sys.modules[__name__])


def define():
    params_utils.define(sys.modules[__name__])
