// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAW_MAKINGPROGRESS_H
#define TECHDRAW_MAKINGPROGRESS_H

#include <memory>
#include <string>

#include <Mod/TechDraw/TechDrawGlobal.h>

namespace Base
{
class SequencerLauncher;
}

namespace TechDraw
{

/** The progress of a view's making in the background: its projection, its
 * faces, a section's cut, a detail's piece, a complex section's aligned
 * pieces (the five sites of startMaking(), StartMaking.h).
 *
 * The making runs on a thread of its own and the window stays usable
 * meanwhile (KeepInteractive): it does not take the input as a loop that
 * owns the GUI thread does. It is a background job
 * (Base::SequencerLauncher::setOwnerCancelOnly): stopped by its view, or by
 * the Stop command, never by the cancel of a sequence running beside it.
 * Stopped, its view keeps the drawing it had, says the update was
 * cancelled, and is touched for the next recompute
 * (DrawViewPart::makingCancelled(); 563, 567).
 */
TechDrawExport std::shared_ptr<Base::SequencerLauncher> makingProgress(const std::string& message);

}  // namespace TechDraw

#endif  // TECHDRAW_MAKINGPROGRESS_H
