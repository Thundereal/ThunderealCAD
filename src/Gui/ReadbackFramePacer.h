/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#ifndef GUI_READBACKFRAMEPACER_H
#define GUI_READBACKFRAMEPACER_H

#include <functional>
#include <utility>

#include <QTimer>

#include "RenderParams.h"
#include "Renderer/Renderer.h"

namespace Gui
{

/// The host's half of Render/ReadbackFrameMode, for a view whose backend
/// reaches the screen through a read-back (Direct3D, Vulkan, Metal:
/// docs/DeviceAdoption.md section 10).
///
/// A pipelined frame shows the newest copy that has landed, which is a
/// frame or two old. In a run of frames that costs nothing to look at
/// and saves the wait; at the end of the run it leaves the screen behind
/// the scene until something draws again -- a highlight that never
/// comes, a view still at its old size. So the host says before each
/// frame whether it is one of a run (begin), and after a pipelined
/// frame it owes the backend one frame that waits (end): asked for by a
/// timer that every further frame puts off, so it comes once, when the
/// run has stopped.
///
/// On the copy route a frame may instead leave its copy to land outside
/// the paint (Renderer::setFrameCatchUp, register 800): the paint shows the
/// newest copy that is back and does not wait for its own, which inside the
/// paint cost a whole GPU frame with nothing else running. Then the host
/// polls for that copy between paints, the application's events running,
/// and when it is here asks for a paint that only presents it
/// (Renderer::setPresentOnly). 'Wait' mode keeps every frame waiting.
class ReadbackFramePacer
{
public:
    /// The values of Render/ReadbackFrameMode.
    enum Mode
    {
        Wait = 0,
        PipelinedAnimation = 1,
        Pipelined = 2,
    };

    /// \a redraw asks the host for a frame; \a renderer gives the host's
    /// backend as it is now (it may have been made again since a frame).
    ReadbackFramePacer(std::function<void()> redraw,
                       std::function<Render::Renderer*()> renderer)
    {
        // Polled for every 2 ms while a copy is on its way, between paints
        _poll.setSingleShot(true);
        _poll.setInterval(2);
        QObject::connect(&_poll, &QTimer::timeout, &_poll,
                         [this, redraw, renderer = std::move(renderer)]() {
                             Render::Renderer *r = renderer();
                             if (!r || _quiet)
                                 return;
                             if (r->landComposite()) {
                                 _present = true;
                                 redraw();
                             }
                             else if (r->compositeInFlight())
                                 _poll.start();
                         });
        _timer.setSingleShot(true);
        // Long enough that a run of frames never meets it, since each
        // frame restarts it at its end; short enough that the frame it
        // asks for does not read as a second, late change.
        _timer.setInterval(50);
        QObject::connect(&_timer, &QTimer::timeout, &_timer,
                         [this, redraw = std::move(redraw)]() {
                             _settle = true;
                             redraw();
                         });
    }

    /// Before the backend's frame. \a animating: the view is redrawing
    /// by itself -- a camera animation, a spin, animated content.
    void begin(Render::Renderer *renderer, bool animating)
    {
        _timer.stop();
        _poll.stop();
        const long mode = RenderParams::getReadbackFrameMode();
        const bool pipelined = !_settle
            && (mode >= Pipelined
                || (mode == PipelinedAnimation && animating));
        _settle = false;
        renderer->setFramePipelined(pipelined);
        renderer->setFrameCatchUp(mode != Wait);
        renderer->setPresentOnly(_present);
        _present = false;
    }

    /// After it. \a drawn: the backend drew the frame. One it did not
    /// draw changes nothing on screen, and asking again for the frame
    /// that waits would only repeat the failure twenty times a second.
    void end(Render::Renderer *renderer, bool drawn)
    {
        if (drawn && renderer->frameTrails())
            _timer.start();
        if (drawn && !_quiet && renderer->compositeInFlight())
            _poll.start();
    }

    /// No catch-up while a picture waits for its pixels
    /// (View3DInventorViewer::pumpFrameDump): its event loop ran the 2 ms poll
    /// over and over, and the paints it asked for -- whole frames, the scene
    /// dirtied by the picture's landing -- were each one more paint for every
    /// picture taken (register 800: a Mac's export frame 4.7 paints, 63 ms,
    /// against 2.00 and 27). Off again, a copy still on its way is polled for,
    /// so the screen catches up even with nothing drawn after.
    void setQuiet(Render::Renderer *renderer, bool quiet)
    {
        _quiet = quiet;
        if (quiet)
            _poll.stop();
        else if (renderer && renderer->compositeInFlight())
            _poll.start();
    }

private:
    QTimer _timer;
    /// Polls for a copy left to land outside the paint.
    QTimer _poll;
    /// The next frame is the catch-up paint the poll asked for.
    bool _present = false;
    /// A picture waits: no catch-up (setQuiet).
    bool _quiet = false;
    /// The next frame is the one the timer asked for: it waits whatever
    /// the mode says.
    bool _settle = false;
};

} // namespace Gui

#endif // GUI_READBACKFRAMEPACER_H
