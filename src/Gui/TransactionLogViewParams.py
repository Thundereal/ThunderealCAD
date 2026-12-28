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
'''Auto code generator for the layout of the transaction panel, in
Preferences/TransactionLogView (docs/TransactionLogGuide.md, section 3).

Generated at build time, as App's WorkerParams: the class is written into
the build tree by generate_from_cog() (src/Gui/CMakeLists.txt) out of
TransactionLogViewParams.cog.h and TransactionLogViewParams.cog.cpp, and
nothing generated is committed.
'''
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Tools'))
import params_utils

from params_utils import ParamBool, ParamString

NameSpace = 'Gui'
ClassName = 'TransactionLogViewParams'
ParamPath = 'User parameter:BaseApp/Preferences/TransactionLogView'
ClassDoc = 'Convenient class to obtain the layout of the transaction panel'

Params = [
    # The panel's three panes -- the transactions and versions, the detail of
    # the row, the value -- side by side when the panel is wide, one above
    # the other when it is tall: what the user left of each (334)
    ParamString('PanesSideBySide', '',
        title='Transaction panel panes, side by side',
        doc="The widths of the transaction panel's three panes when it is wide "
            "enough to have them side by side, as the user left them: pixels, "
            "comma separated. Empty: in the proportion 3:2:2."),
    ParamString('PanesStacked', '',
        title='Transaction panel panes, stacked',
        doc="The heights of the transaction panel's three panes when it is "
            "tall and they are one above the other, as the user left them: "
            "pixels, comma separated. Empty: in the proportion 3:2:2."),
    # The list of transactions (register 1301): which columns it shows, how
    # wide and in what order, each by the column's name, so that a column that
    # comes or goes with a version of the program leaves the rest as they are
    ParamString('ColumnsShown', '',
        title='Transaction panel: columns shown',
        doc="Which columns the list of transactions shows, by name, comma "
            "separated: \"Kind\" is shown, \"-Time\" is not. One not named here "
            "is as at first: Name, Objects and Time shown; Kind, View, Author, "
            "Seq and Branch not."),
    ParamString('ColumnWidths', '',
        title='Transaction panel: width of the columns',
        doc="The widths of the columns of the list of transactions as the user "
            "left them: \"Name=300,Time=90\", in pixels. Empty: each as wide as "
            "what it shows, the name as wide as there is room."),
    ParamString('ColumnOrder', '',
        title='Transaction panel: order of the columns',
        doc="The columns of the list of transactions from left to right, by "
            "name, comma separated, as the user left them. One not named here "
            "stands after the one it follows at first. Empty: Name, Objects, "
            "Time, Kind, View, Author, Seq, Branch."),
    # Whether the diff bar draws the two values over their objects (336): it
    # was the pair list's last item, "nothing", which nothing remembered
    ParamBool('DiffInView', True,
        title='Transaction panel: changes shown in the 3D view',
        doc="Whether the transaction panel, and a merge's preview, draw the two "
            "values compared over their objects in the 3D view: the box \"Show in "
            "the 3D view\" in front of the pair compared, as it was left."),
]


def declare():
    params_utils.declare_begin(sys.modules[__name__])
    params_utils.declare_end(sys.modules[__name__])


def define():
    params_utils.define(sys.modules[__name__])
