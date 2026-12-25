// SPDX-License-Identifier: LGPL-2.1-or-later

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

#ifndef GUI_INVENTOR_DISTINCTCOLOR_H
#define GUI_INVENTOR_DISTINCTCOLOR_H

#include <Inventor/SbColor.h>
#include <FCGlobal.h>

/** A highlight made distinct from what it lights.
 *
 * \a color is a highlight -- the selection's or the pre-selection's -- and
 * \a other the colour of the thing it is to light. Where the two are closer
 * than View/SelectionColorDifference the eye would see no change, so \a res
 * is given another hue and true is returned; otherwise \a res is left alone
 * and false is returned. What the render cache does for a shape's elements
 * (SoFCRenderCache.cpp), for whatever lights itself in the same colours: a
 * dragger's handles, an annotation drawn in an edit.
 */
GuiExport bool makeDistinctColor(SbColor& res, const SbColor& color, const SbColor& other);

#endif  // GUI_INVENTOR_DISTINCTCOLOR_H
