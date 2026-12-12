// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_PAGESNAP_H
#define TECHDRAWGUI_PAGESNAP_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QPointF>
#include <QRectF>
#include <Qt>

#include <Base/Vector3D.h>
#include <Gui/InputHint.h>

class QGraphicsScene;

namespace TechDraw
{
class DrawViewPart;
}

namespace TechDrawGui
{
class QGIViewPart;

/// Where a click or a drag on a page lands: on what the page highlights
/// under the pointer (its preselection) -- a vertex or a centre mark
/// exactly, an edge at its point nearest the pointer -- or, with the free
/// key held or nothing highlighted, exactly at the pointer. Shared by the
/// cosmetic point mode (QGVPage) and the section line's drag
/// (QGISectionLine), registers 427 and 428.
namespace PageSnap
{

/// The key that places freely, without snapping. Named here alone, and
/// read through isFree() alone: a desktop that takes it for itself (some
/// Linux desktops move a window by Alt and a drag) is given another by
/// this line and the key in freeKey().
constexpr Qt::KeyboardModifier FreeModifier = Qt::AltModifier;

inline bool isFree(Qt::KeyboardModifiers modifiers)
{
    return modifiers.testFlag(FreeModifier);
}

/// FreeModifier as a hint shows it
inline Gui::InputHint::UserInput freeKey()
{
    return Gui::InputHint::UserInput::ModifierAlt;
}

enum class Kind
{
    None,   ///< no view there
    Free,   ///< the pointer itself
    Vertex, ///< a vertex or a centre mark, exactly
    Edge    ///< the edge's point nearest the pointer
};

struct Target
{
    Kind kind = Kind::None;
    TechDraw::DrawViewPart* view = nullptr;
    QGIViewPart* item = nullptr;
    /// the point in the view's geometry: scaled, as its items are drawn
    /// (an item at a geometry point p sits at Rez::guiX(p) in the view)
    Base::Vector3d geom;
    /// the same point on the page
    QPointF scenePos;
};

/// The innermost view of a part under a point of the page (a projection
/// group's own view, not the group), or null
QGIViewPart* viewAt(QGraphicsScene* scene, const QPointF& scenePos);

/// Where a pointer at \a scenePos lands. With \a only, the target is in
/// that view or nowhere (a section line snaps to its base view); else in
/// the view that is highlighted, or the view under the pointer. \a reach
/// is the pixel under the pointer, in page coordinates: the highlight is
/// under the pointer when its shape overlaps it, as the page's hover takes
/// it (QGraphicsView::items() of a point); empty, when it holds the point.
Target resolve(QGraphicsScene* scene, const QPointF& scenePos, bool free,
               QGIViewPart* only = nullptr, const QRectF& reach = QRectF());

/// The vertex, centre mark or edge of \a view under a point of the page,
/// the topmost shown, none inside \a exclude (a section line is drawn
/// inside its base view): what a drag, which takes the mouse from the
/// page's hover, preselects for itself
QGraphicsItem* elementAt(QGraphicsScene* scene, const QPointF& scenePos, QGIViewPart* view,
                         const QGraphicsItem* exclude);

/// A geometry point of a view as a cosmetic vertex stores it: unrotated,
/// unscaled, Y up (as Midpoints and Quadrants store theirs)
Base::Vector3d canonical(TechDraw::DrawViewPart* view, const Base::Vector3d& geom);

}  // namespace PageSnap
}  // namespace TechDrawGui

#endif
