/***************************************************************************
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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

#ifndef DrawGuiUtil_h_
#define DrawGuiUtil_h_

#include <string>
#include <QCoreApplication>
#include <QGraphicsItem>

#include <Base/Tools2D.h>
#include <Base/Vector3D.h>
#include <Gui/ModelPick.h>
#include <Mod/TechDraw/TechDrawGlobal.h>


class QComboBox;
class QPointF;
class QRectF;

namespace App {
class DocumentObject;
}

namespace Part {
class Feature;
}

namespace TechDraw {
class DrawPage;
class DrawView;
class DrawViewDimension;
class DrawViewPart;
class LineGenerator;
}
namespace Gui {
class ActionGroup;
class Command;
namespace TaskView {
class TaskDialog;
}
}

namespace TechDrawGui
{
class QGIEdge;

/// Convenient utility functions for TechDraw Gui Module
class TechDrawGuiExport DrawGuiUtil {
    Q_DECLARE_TR_FUNCTIONS(TechDrawGui::DrawGuiUtil)
    public:
    /// What a command wants its page for, which the hint says while it waits
    /// for one (register 861)
    enum class PageUse
    {
        PutOn,       ///< its result goes on the page
        WorkOn,      ///< it is for something on the page
        Redraw,
        Export,
        FillFields   ///< the fields of the page's template
    };
    static TechDraw::DrawPage* findPage(Gui::Command* cmd, bool findAny = false,
                                        PageUse use = PageUse::PutOn);
    static TechDraw::DrawPage* findPage(Gui::Command* cmd, PageUse use)
    {
        return findPage(cmd, false, use);
    }
    /** Show a command's panel that makes or changes something: it works
     * as an edit (Gui::TaskView::TaskDialog::setEditLike) -- Escape ends
     * nothing and says what does, End edit and Cancel edit end it with its
     * OK and its Cancel (Gui::EditEnd) -- as an edit's panel does, and as PartDesign's do.
     */
    static void showCreationDialog(Gui::TaskView::TaskDialog* dlg);

    /// Cancel's, for a panel that made \a obj: whether its step is aborted by
    /// now or closed by something done after it, the object goes. A step of
    /// its own named \a step then (register 1473)
    static void removeMade(App::DocumentObject* obj, const char* step);

    /// The decimal places a dimension's text is written with, -1 for a text
    /// that names none
    static int decimalPlaces(const TechDraw::DrawViewDimension* dim);
    /// Whether locking the position of \a view does something: not for a view
    /// that has no place of its own (a dimension, a weld symbol), nor for the
    /// front view of a projection group, which always stays locked in it
    static bool canLock(const TechDraw::DrawView* view);

    /** Ask for what a command needs of the model, clicked with nothing of that selected
     * (Gui::ModelPick::start(), false likewise), for the page that is active now
     */
    static bool pickInModel(Gui::Command* cmd, std::vector<Gui::ModelPick::Step> steps);
    /** The document whose selection a command works on, for getSelectionEx(): the active
     * one, or all, "*", with what was picked for it in the model
     */
    static const char* selectionScope(const Gui::Command* cmd);
    /// Whether a view can be made of it: a shape, a group or a link
    static bool isDrawable(App::DocumentObject* obj);
    static bool isDraftObject(App::DocumentObject* obj);
    static bool isArchObject(App::DocumentObject* obj);
    static bool isArchSection(App::DocumentObject* obj);

    static bool needPage(Gui::Command* cmd, bool findAny = false);
    /// A selection \a cmd cannot use: the box "Incorrect Selection", and one
    /// line naming the command as its menu shows it and saying \a what to
    /// select -- "Add Cosmetic Arc: select three vertices: ..." (register 627)
    static void refuseSelection(Gui::Command* cmd, const QString& what);
    /// The command called \a name, or \a fallback where there is none. A
    /// toolbar group runs its entries' code as itself: it passes the entry
    /// it runs, found so, and what the entry says -- a refusal's name above
    /// all -- is the entry's, not the group's (registers 619, 627)
    static Gui::Command* commandNamed(const char* name, Gui::Command* fallback = nullptr);
    static bool needView(Gui::Command* cmd, bool partOnly = true);
    //! The part view a document object is or is on: the view itself, or a
    //! dimension, balloon, leader, annotation, weld symbol or hatch of one.
    //! Null for anything else.
    static TechDraw::DrawViewPart* viewPartOf(App::DocumentObject* obj);
    static void dumpRectF(const char* text, const QRectF& r);
    static void dumpPointF(const char* text, const QPointF& p);
    static std::pair<Base::Vector3d, Base::Vector3d> get3DDirAndRot();
    static std::pair<Base::Vector3d, Base::Vector3d> getProjDirFromFace(App::DocumentObject* obj,
                                                                       std::string faceName);
    static void loadArrowBox(QComboBox* qcb);
    static void loadLineStandardsChoices(QComboBox* combo);
    static void loadLineStyleChoices(QComboBox* combo, TechDraw::LineGenerator* generator = nullptr);
    static QIcon iconForLine(size_t lineNumber, TechDraw::LineGenerator* generator);

    static double roundToDigits(double original, int digits);

    static bool isSelectedInTree(QGraphicsItem *item);
    static void setSelectedTree(QGraphicsItem *item, bool selected);

    //! rotate the owning view so that the picked geometry lines up with
    //! direction.  the view is rotated by the smallest angle that achieves
    //! the alignment, so a 145 degree correction is applied as -35.
    /// Each entry of a command group named as its command is: the menu
    /// text, the tool tip and the status tip, so a command has one name
    /// in a menu, on a button and in a drop-down (register 610). An entry
    /// is matched to its command by its object name.
    static void entriesAsTheirCommands(Gui::ActionGroup* group);
    static void rotateToAlign(const QGIEdge* edge, const Base::Vector2d& direction);
    static void rotateToAlign(TechDraw::DrawViewPart* view,
                              const Base::Vector2d& oldDirection,
                              const Base::Vector2d& newDirection);

};

} //end namespace TechDrawGui
#endif
