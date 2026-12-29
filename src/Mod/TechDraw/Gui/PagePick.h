// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_PAGEPICK_H
#define TECHDRAWGUI_PAGEPICK_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <vector>

#include <QList>
#include <QPointF>
#include <Qt>

class QGraphicsItem;
class QGraphicsScene;

namespace TechDrawGui
{

/// Which item under the pointer a page highlights and picks (register
/// 442, the user's order): a point first -- vertex, cosmetic vertex or
/// centre mark -- then an edge, a leader line or arrow, a label, a face;
/// the nearest of one kind, the topmost of equals. Mod/TechDraw/General/
/// PickByKind, read live; off, the topmost item takes the pointer as Qt
/// gives it.
///
/// The order is applied by steering Qt's own dispatch, never by the paint
/// order: for one hover or press, the items above the one picked that
/// would take the event before it stop accepting it, and accept it again
/// right after (PagePick::Steer). Each item keeps its own highlight,
/// preselection, selection and drag code.
namespace PagePick
{

enum class Kind
{
    Point = 0,
    Edge = 1,
    Leader = 2,
    Label = 3,
    Face = 4,
    None = 5  ///< not in the order: never picked, never switched off, never passed
};

/// whether the order is on (the preference)
bool enabled();

/// The kind of an item: its own, or for a part of something ranked (the
/// text of a dimension's label) the kind of the nearest ranked ancestor.
Kind kindOf(const QGraphicsItem* item);

/// Takes \a item, and every part of it, out of the order while \a pickable
/// is false, and back in (register 837): a dimension the Dimension tool keeps
/// out of its way while it runs (QGIViewDimension::setPickable()). The
/// tool's own switch, kept on the item -- never read from the hover or the
/// buttons an item takes, which Steer turns off for one dispatch on what lies
/// above its target.
void setPickable(QGraphicsItem* item, bool pickable);

/// The item of \a under (topmost first, as QGraphicsView::items() of the
/// pointer gives them) the order picks for a pointer at \a scenePos: the
/// best kind, the nearest of a kind, the topmost of equals. Null when
/// nothing under the pointer is ranked, or when the order is off. For a
/// view's label it is the view.
QGraphicsItem* pick(const QList<QGraphicsItem*>& under, const QPointF& scenePos);

/// For one dispatch, the items of \a under that would take the event before
/// \a picked -- above it, not its ancestors, accepting the event -- stop
/// accepting it; the destructor gives it back, also when the dispatch
/// throws, and only to items still in \a scene (a press may open a dialog
/// whose edit deletes items). A nested dispatch makes its own and switches
/// off only what is still on, so the two never undo each other's. An item
/// above \a picked that takes the event and is outside the order (not a
/// view, nor a view's label or frame) stops the steering: it takes the event
/// as drawn on top.
class Steer
{
public:
    enum class What
    {
        Hover,
        Press
    };

    /// \a picked null: nothing is switched off
    Steer(QGraphicsScene* scene, const QList<QGraphicsItem*>& under, QGraphicsItem* picked,
          What what, Qt::MouseButton button = Qt::NoButton);
    ~Steer();
    Steer(const Steer&) = delete;
    Steer& operator=(const Steer&) = delete;

    /// the items switched off, for the hover's leave of what was hovered
    const std::vector<QGraphicsItem*>& switchedOff() const
    {
        return m_items;
    }
    /// the item the event goes to: \a picked or its nearest ancestor that
    /// takes it; null when nothing is steered
    QGraphicsItem* target() const
    {
        return m_target;
    }

private:
    QGraphicsScene* m_scene;
    What m_what;
    QGraphicsItem* m_target = nullptr;
    std::vector<QGraphicsItem*> m_items;
    std::vector<Qt::MouseButtons> m_buttons;
};

/// the item of \a items that a hover goes to first, as Qt picks it: the
/// topmost accepting hover events; null when none does
QGraphicsItem* hoverLeaf(const QList<QGraphicsItem*>& items);

}  // namespace PagePick
}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_PAGEPICK_H
