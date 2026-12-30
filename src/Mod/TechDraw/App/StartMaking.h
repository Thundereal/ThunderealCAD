// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#ifndef TECHDRAW_STARTMAKING_H
#define TECHDRAW_STARTMAKING_H

#include <memory>

#include <QFutureWatcher>
#include <QtConcurrentRun>

#include <App/WriteScope.h>
#include <Base/Parameter.h>

#include "DrawViewPart.h"

namespace TechDraw
{

/** A view's projection, faces, section or detail cut: `work` on a worker
 * thread, then `finished` on this one when it ends, through `watcher` --
 * or, where views make inline (DrawView::makesInline: a console process,
 * or the preference), both now, in that order, on this thread, done when
 * this returns (docs/WorkerProcess.md sec 39). `finished` tells a failure
 * of `work` by the progress `work` cancels, as it does from a thread.
 *
 * What ends for a `view` that is in no document by then -- deleted meanwhile,
 * or the step undone that made it, and kept for a redo -- is dropped: a
 * section's cut that came to one ended the program (register 1493).
 */
template<class Work, class Finished>
void startMaking(DrawViewPart& view, std::unique_ptr<QFutureWatcher<void>>& watcher, Work work,
                 Finished finished)
{
    // No parameter read or written in `work`, whichever thread runs it: what
    // it needs is read before, on this thread, and passed in by value
    // (ParameterWorkerScope; a read there crashed in Xerces, 2026-11-30)
    auto guarded = [work]() {
        ParameterWorkerScope scope("TechDraw");
        work();
    };
    // What `finished` writes -- the projection, a section's cut, the saved
    // geometry of the dimensions it has recomputed -- is the view's recompute
    // ending, late when a thread made it and the event loop delivers it: a
    // recompute's output, said so to who asks what a write is. A worker
    // recompute under way is not dropped for it (docs/WorkerProcess.md sec 92)
    auto derived = [&view, finished]() {
        App::WriteScope scope(App::WriteCause::Recompute);
        if (view.takesMaking()) {
            finished();
        }
    };
    if (DrawView::makesInline()) {
        watcher.reset();
        guarded();
        derived();
        return;
    }
    watcher.reset(new QFutureWatcher<void>());
    QObject::connect(watcher.get(), &QFutureWatcherBase::finished, watcher.get(), derived);
    watcher->setFuture(QtConcurrent::run(guarded));
}

}  // namespace TechDraw

#endif  // TECHDRAW_STARTMAKING_H
