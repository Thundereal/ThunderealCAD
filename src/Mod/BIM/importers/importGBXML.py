# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2015 Yorik van Havre <yorik@uncreated.net>              *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

__title__ = "FreeCAD GbXml exporter"
__author__ = "Yorik van Havre"
__url__ = "https://www.freecad.org"

## @package importGBXML
#  \ingroup ARCH
#  \brief GBXML file format exporter
#
#  This module provides tools to export GBXML files.

import FreeCAD

if FreeCAD.GuiUp:
    from draftutils.translate import translate
else:
    # \cond
    def translate(ctx, txt):
        return txt

    # \endcond


def export(objectslist, filename):
    """Raises: this export was never finished (register 915).

    What was here wrote text into a file opened as binary, so it raised at its
    first line, the file emptied; and what it would have written was no XML:
    text before the root, tags without an end, spaces closed twice, and
    surfaces referred to that it never wrote. Nothing registers it as an
    export; a script that calls it is told, and no file is touched.
    """

    raise NotImplementedError(translate("Arch", "The gbXML export is not finished"))
