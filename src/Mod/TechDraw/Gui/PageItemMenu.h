// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_PAGEITEMMENU_H
#define TECHDRAWGUI_PAGEITEMMENU_H

#include <Mod/TechDraw/TechDrawGlobal.h>

class QMenu;
class QPointF;

namespace TechDrawGui
{
class QGVPage;

/// The menu of what is at a place on a page (register 375): the extras of a
/// dimension, a view, a line of a view, a balloon or a note, done there and
/// then, with no task panel. Every entry is one undo step, booked to the page
/// the item is on whether or not it is the active one, and works on every
/// selected item of the kind when the item is one of them. An entry that does
/// not apply is not there.
namespace PageItemMenu
{

/// Puts into \a menu the entries for the item of \a page the pick order gives
/// at \a scenePos, and selects the item unless it is selected already. False,
/// with nothing put in and nothing selected, where there is none, or while a
/// task panel or an edit is open, whose picks the selection is.
bool fill(QMenu* menu, QGVPage* page, const QPointF& scenePos);

/// Whether there is an item at \a scenePos whose menu this would be
bool hasItemAt(QGVPage* page, const QPointF& scenePos);

}  // namespace PageItemMenu
}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_PAGEITEMMENU_H
