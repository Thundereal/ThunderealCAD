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

#ifndef PMIGUI_TASKCALLOUT_H
#define PMIGUI_TASKCALLOUT_H

#include <App/DocumentObserver.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>

class QCheckBox;
class QDoubleSpinBox;
class QPlainTextEdit;
class QSpinBox;

namespace PMI
{
class Callout;
}

namespace PMIGui
{

/** What a double click on an annotation edits (register 974): a dimension's
 * deviations and decimals, a note's text, and for every kind the text height
 * and whether it is placed automatically. Each change is written to the
 * annotation at once, so the view follows; the dialog around it makes all of
 * it one undo step, or puts it back.
 *
 * Only the field the user changed is written, and a number is shown whole
 * (the exact field of register 724): a file's 0.00127 mm, finer than the
 * decimals a field shows by default, is not rounded because another row of
 * the panel was changed.
 *
 * A row is there only for the kinds that have its property: to add one, make
 * the field in the constructor with what writes it, and read it in fill().
 */
class TaskCallout: public QWidget
{
    Q_OBJECT

public:
    explicit TaskCallout(PMI::Callout* obj, QWidget* parent = nullptr);

    PMI::Callout* object() const;
    /// The fields from the annotation: after something else changed it
    void fill();
    /// A note just made: its text selected and the keys going to it
    void typeText();
    /// The text height the user gave in this panel, typed or applied to all;
    /// 0 when it was left as it was
    double givenTextHeight() const;

private:
    /// After a field wrote its property: the annotation drawn again, with
    /// what is stacked on it
    void changed();

    /// Every annotation of the part at this one's text height
    void applyToAll();

    App::DocumentObjectT _obj;
    bool _filling = false;
    bool _heightGiven = false;

    QDoubleSpinBox* _upper = nullptr;
    QDoubleSpinBox* _lower = nullptr;
    QSpinBox* _decimals = nullptr;
    QPlainTextEdit* _text = nullptr;
    QDoubleSpinBox* _textHeight = nullptr;
    QCheckBox* _autoPlace = nullptr;
};

/** The panel of one annotation, of any kind: a geometric tolerance's frame
 * builder first, then what TaskCallout has. OK is one undo step, Cancel puts
 * back what was changed; the edit ended from elsewhere (End edit, the next
 * annotation double clicked) keeps it, as OK does. A text height given in
 * the panel and kept is the size of the annotations made after it
 * (PMIGuiParams::TextHeight), in every document and after a restart.
 *
 * For an annotation its command has just made (\a made) the panel is part
 * of that command's step: OK ends the step, Cancel takes the annotation
 * away again.
 */
class TaskDlgCallout: public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    explicit TaskDlgCallout(PMI::Callout* obj, bool made = false);

    /// The annotation it edits, or null once that is gone
    App::DocumentObject* object() const
    {
        return _obj.getObject();
    }

    bool accept() override;
    bool reject() override;
    /// The edit ends without OK or Cancel: what was changed is kept, as one
    /// undo step. Nothing once either button has ended it
    void keep();
    /// The annotation was changed from outside the panel (dragged in the
    /// view): the fields show what it has now
    void refill();
    QDialogButtonBox::StandardButtons getStandardButtons() const override
    {
        return QDialogButtonBox::Ok | QDialogButtonBox::Cancel;
    }

private:
    TaskCallout* _widget = nullptr;
    App::DocumentObjectT _obj;
    bool _ended = false;
};

}  // namespace PMIGui

#endif  // PMIGUI_TASKCALLOUT_H
