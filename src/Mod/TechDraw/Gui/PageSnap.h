// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_PAGESNAP_H
#define TECHDRAWGUI_PAGESNAP_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QPointF>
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

}  // namespace PageSnap
}  // namespace TechDrawGui

#endif
