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

#ifndef PMIGUI_TASKCLIP_H
#define PMIGUI_TASKCLIP_H

#include <memory>
#include <optional>
#include <vector>

#include <QPointer>
#include <QTimer>
#include <QWidget>

#include <App/DocumentObserver.h>
#include <Base/Placement.h>
#include <Gui/InventorBase.h>
#include <Gui/Selection/Selection.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/View3DInventor.h>

class ClipDragger;
class QCheckBox;
class QLabel;
class QPushButton;
class SoClipPlane;
class SoDragger;

namespace Gui
{
class HandlesOnlyPicked;
class QuantitySpinBox;
class ViewerContext;
}

namespace PMI
{
class View;
}

namespace PMIGui
{

/** Where a PMI view cuts the part open, set in the 3D view (register 1306):
 * the handle of View > Clipping Plane on the view's own ClipPlane, and the
 * same by number beside it. The plane's place is where the handle stands; what
 * is on its z side, toward the reader, is cut away. Whatever changes it is an
 * undo step: a drag, a value, a button. While the handle shows nothing else is
 * picked in its 3D view (register 1475).
 */
class TaskClip: public QWidget, public Gui::SelectionObserver
{
    Q_OBJECT

public:
    TaskClip(PMI::View* view, Gui::View3DInventor* mdi, QWidget* parent = nullptr);
    ~TaskClip() override;

    /// The first plane: its own if it has one, else through what is selected,
    /// else through the middle of the part, facing the reader
    void begin(const std::optional<Base::Placement>& selected);
    /// The view's plane, clip or camera is another one now
    void refresh();
    /// The handle is taken out of the 3D view; nothing is changed from then on
    void end();

    /// The plane through what is selected as \a view's reader has it: that of
    /// a flat face; one along the axis of a hole or a pin, turned to the
    /// reader as far as the axis lets it. None for anything else
    static std::optional<Base::Placement> throughSelected(const PMI::View* view);

Q_SIGNALS:
    /// A step is made, with this id
    void stepMade(int id);

private:
    PMI::View* view() const;
    void change(const char* name, const Base::Placement& plane, bool on);
    void write(const Base::Placement& plane, bool on);
    void place(const char* name, const Base::Placement& plane);
    void setUpHandle();
    void showHandle();
    void showFields();
    void showThrough();
    void onSelectionChanged(const Gui::SelectionChanges& what) override;
    void say(const QString& what);
    void showHint();
    /// Whether the cut does not face the reader, from either side: a drawing
    /// page has no section for it (TechDrawPMI._plan())
    bool isTilted() const;
    void resizeEvent(QResizeEvent* event) override;
    /// The part as the 3D view shows it: its middle, and how large it is
    Base::Vector3d middle(double& size) const;
    /// What the plane is by the handle now
    Base::Placement byHandle() const;
    void moved();
    void dropped();
    void setPosition(double value);
    void setTilt();
    void flip();
    void faceReader();
    void takeSelected();

    App::DocumentObjectT _view;
    QPointer<Gui::View3DInventor> _mdi;
    std::weak_ptr<const void> _life;
    Gui::CoinPtr<SoClipPlane> _clip;
    Gui::CoinPtr<ClipDragger> _handle;
    std::unique_ptr<Gui::HandlesOnlyPicked> _picking;
    bool _in = false;
    /// The step of the drag that goes on, once it has moved the cut
    int _step = 0;
    bool _busy = false;
    /// What there is to say of the last thing done, before any hint
    QString _saying;
    /// Many selected in one go are looked at once
    QTimer _selected;
    Base::Placement _first;
    double _size = 0.0;

    QCheckBox* _on;
    QCheckBox* _show;
    Gui::QuantitySpinBox* _position;
    Gui::QuantitySpinBox* _tiltUp;
    Gui::QuantitySpinBox* _tiltSide;
    QPushButton* _flip;
    QPushButton* _face;
    QPushButton* _through;
    QPushButton* _over;
    QLabel* _hint;
};

class TaskDlgClip: public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgClip(PMI::View* view, Gui::View3DInventor* mdi);
    ~TaskDlgClip() override;

    App::DocumentObject* object() const
    {
        return _obj.getObject();
    }
    bool accept() override;
    bool reject() override;
    /// The edit ends without OK or Cancel: the plane stays as it is
    void keep();
    QDialogButtonBox::StandardButtons getStandardButtons() const override
    {
        return QDialogButtonBox::Ok | QDialogButtonBox::Cancel;
    }
    /// Each change is a step of its own, which Cancel takes back
    bool holdsTransaction() const override
    {
        return false;
    }

    /// Its edit is over, and it goes as soon as the event handled now is done
    bool isOver() const
    {
        return _ended;
    }

    /// The panel of \a view, if one is up
    static TaskDlgClip* of(const App::DocumentObject* view);
    /// The plane, the clip or the camera of \a view changed
    static void changed(const App::DocumentObject* view);
    /// Another PMI view, or none, is active in \a viewer: the panel of the one
    /// that was goes, and keeps what it made
    static void left(const Gui::ViewerContext* viewer);

private:
    App::DocumentObjectT _obj;
    /// The one that was active before
    App::DocumentObjectT _before;
    QPointer<Gui::View3DInventor> _mdi;
    TaskClip* _widget = nullptr;
    std::vector<int> _steps;
    bool _ended = false;
};

}  // namespace PMIGui

#endif  // PMIGUI_TASKCLIP_H
