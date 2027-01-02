// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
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
#ifndef FREECAD_START_MOUSESTYLEWIDGET_H
#define FREECAD_START_MOUSESTYLEWIDGET_H

#include <array>

#include <QFrame>

#include <Base/Type.h>

class QLabel;

namespace StartGui
{

class MouseDrawing;

/** What the mouse does in a navigation style: how the view is turned, moved and zoomed,
 * each as a drawing of a mouse with what to press filled in, and below it in the words
 * the preferences have for it (register 1693).
 */
class MouseStyleWidget: public QFrame
{
    Q_OBJECT
public:
    explicit MouseStyleWidget(QWidget* parent = nullptr);

    void setStyle(Base::Type navigationStyle);
    void retranslateUi();

    /// No narrower than one of the three, which go under each other then
    QSize minimumSizeHint() const override;

protected:
    void resizeEvent(QResizeEvent* event) override;
    void changeEvent(QEvent* event) override;

private:
    void fitText();
    /// How wide one of the three is, no word broken
    int columnWidth() const;

    struct Column
    {
        QLabel* title {nullptr};
        MouseDrawing* drawing {nullptr};
        QLabel* text {nullptr};
    };
    std::array<Column, 3> _columns;
    Base::Type _navigationStyle;
};

}  // namespace StartGui

#endif  // FREECAD_START_MOUSESTYLEWIDGET_H
