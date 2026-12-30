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
#ifndef GUI_TASKVIEWDIRECTION_H
#define GUI_TASKVIEWDIRECTION_H

#include <memory>
#include <optional>

#include <QPointer>
#include <QTimer>
#include <QWidget>

#include <Inventor/SbRotation.h>
#include <Inventor/SbVec3f.h>
#include <Inventor/nodes/SoCamera.h>
#include <Inventor/sensors/SoNodeSensor.h>

#include <Base/Vector3D.h>
#include <Gui/InventorBase.h>
#include <Gui/Selection/Selection.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/ViewAngles.h>
#include <fastsignals/signal.h>

class QGridLayout;
class QPushButton;
class QRadioButton;

namespace Gui
{

class QuantitySpinBox;
class View3DInventor;
class View3DInventorViewer;

/** Where a 3D view looks from, by angles (register 1497): azimuth, elevation and
 * roll, and how far one press of a field's arrow turns. The fields turn the 3D
 * view, and whatever else turns it -- the mouse, the cube, a command -- changes
 * the fields: always the same numbers, whichever way.
 *
 * What the fields turn it about is chosen: the middle of the 3D view, of all
 * that is visible, or of the selected. That point stays where it is on the
 * screen, and the mark of the rotation center stands at it. Another one chosen
 * moves nothing.
 */
class GuiExport ViewDirection: public QWidget, public SelectionObserver
{
    Q_OBJECT

public:
    enum Center
    {
        OfView,
        OfPart,
        OfSelected,
    };

    explicit ViewDirection(View3DInventor* mdi, QWidget* parent = nullptr);
    ~ViewDirection() override;

    ViewAngles angles() const
    {
        return _angles;
    }
    /// The 3D view looks along \a angles, turned about the chosen center
    void turnTo(const ViewAngles& angles);
    /// It looks at what faces \a toward, the picture upright
    void face(const Base::Vector3d& toward);
    /// A button of the same row as Front and Top, below them
    void addStart(QPushButton* button);
    /// The fields and the mark by the 3D view's camera as it is now
    void refresh();
    /// The mark goes, and nothing turns the 3D view from then on
    void end();

protected:
    void onSelectionChanged(const SelectionChanges& msg) override;

private:
    View3DInventorViewer* viewer() const;
    void watchCamera();
    /// The 3D view turned: by the fields, or by anything else
    void cameraMoved();
    void showFields();
    void setCenter(int which);
    /// What is selected now, by name, and the center at it
    void takeSelected();
    /// The two middles anew, if they may have changed
    void look();
    /// The center anew, and the mark at it
    void placeCenter();

    QPointer<View3DInventor> _mdi;
    std::weak_ptr<const void> _life;
    SoNodeSensor _sensor;
    fastsignals::scoped_connection _camera;
    fastsignals::scoped_connection _changed;
    fastsignals::scoped_connection _shown;
    QTimer _selection;

    /// What the fields were given last: one that loses the focus may say its
    /// value again, which turns nothing
    double _said[3] {0.0, 0.0, 0.0};
    ViewAngles _angles;
    Center _which = OfView;
    SbVec3f _center {0, 0, 0};
    /// The eye from the center, as the camera has it: held while the fields
    /// turn, so that no turn adds the rounding of the ones before
    Base::Vector3d _eye;
    /// The camera as the fields left it
    SbVec3f _position {0, 0, 0};
    SbRotation _orientation;
    /// The middle of what is visible and that of the selected, and whether they
    /// may have changed
    std::optional<SbVec3f> _middle;
    std::optional<SbVec3f> _selected;
    bool _stale = true;

    QuantitySpinBox* _azimuth;
    QuantitySpinBox* _elevation;
    QuantitySpinBox* _roll;
    QuantitySpinBox* _step;
    QRadioButton* _ofView;
    QRadioButton* _ofPart;
    QRadioButton* _ofSelected;
    QWidget* _name;
    QGridLayout* _starts;
};

/** The panel of View > View Direction, for one 3D view. It changes nothing of
 * the document, and has a Close alone.
 */
class GuiExport TaskDlgViewDirection: public TaskView::TaskDialog
{
    Q_OBJECT

public:
    explicit TaskDlgViewDirection(View3DInventor* mdi, const QString& title = QString());
    ~TaskDlgViewDirection() override;

    /// The panel of \a mdi's, which is raised where it is up. One of another 3D
    /// view makes way
    static void show(View3DInventor* mdi);
    /// Whether show() would: no other panel is in the way
    static bool mayShow();
    /// What to say where it may not
    static QString whyNot();

    View3DInventor* mdi() const
    {
        return _mdi;
    }
    ViewDirection* widget() const
    {
        return _widget;
    }
    /// The 3D view's camera as the panel found it
    void putBack();

    QDialogButtonBox::StandardButtons getStandardButtons() const override
    {
        return QDialogButtonBox::Close;
    }
    bool isAllowedAlterDocument() const override
    {
        return true;
    }
    /// What is selected is everybody's: "The selected", and View front face
    bool usesOwnSelection() const override
    {
        return false;
    }
    bool holdsTransaction() const override
    {
        return false;
    }
    void closed() override;

private:
    QPointer<View3DInventor> _mdi;
    CoinPtr<SoCamera> _found;
    QPointer<ViewDirection> _widget;
};

}  // namespace Gui

#endif  // GUI_TASKVIEWDIRECTION_H
