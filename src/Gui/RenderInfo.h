// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_RENDER_INFO_H
#define GUI_RENDER_INFO_H

#include <string>
#include <vector>
#include <QString>
#include <FCGlobal.h>

using PyObject = struct _object;
class QLabel;

namespace Gui {

class View3DInventorViewer;

/** What draws a 3D view, against what the setting asks for (register 838)
 *
 * The one answer behind the Render engine page's "In use" and the Python
 * getRenderInfo(). Read only: it asks a view for the renderer it has and
 * never makes one.
 */
struct GuiExport RenderInfo
{
    /// RenderParams Type as it stands; "Default" with nothing stored
    std::string type;
    /// The backend that runs, by the name the setting lists it under; empty
    /// with none, or while it has not started
    std::string backend;
    /// The graphics adapter it runs on, by the name people know
    /// (Render::Renderer::adapterName()); empty where that is not known
    std::string adapter;
    /// The same with ids and driver (Render::Renderer::deviceName())
    std::string device;
    /// Why something else than \a type draws; empty where it does
    std::string fellBack;
    /// The setting is for the old rendering, without the engine
    bool engineOff = false;

    static RenderInfo ofViewer(const View3DInventorViewer &viewer);
    /// The open 3D views', each different answer once
    static std::vector<RenderInfo> ofOpenViews();
    /// The Render engine page's text: a line for each of ofOpenViews()
    static QString inUse();
    /// The tool tip of that text: what it is, and the full device line of
    /// each view's backend and why it is not the one asked for, for a report
    static QString inUseToolTip();
    /// Keep \a label at inUse() for as long as it is shown: a backend
    /// started or changed by Apply is known only after the views' next frame
    static void follow(QLabel *label);

    bool operator==(const RenderInfo &other) const;
    /// The dict of getRenderInfo(), a new reference
    PyObject *getPyObject() const;
};

} // namespace Gui

#endif // GUI_RENDER_INFO_H
