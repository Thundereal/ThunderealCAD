// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <QLabel>
# include <QStringList>
# include <QTimer>
#endif

#include <CXX/Objects.hxx>
#include <App/Application.h>
#include <App/Document.h>

#include "RenderInfo.h"
#include "Application.h"
#include "Document.h"
#include "RenderParams.h"
#include "Renderer/Renderer.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"

using namespace Gui;

RenderInfo RenderInfo::ofViewer(const View3DInventorViewer &viewer)
{
    RenderInfo info;
    info.type = RenderParams::getType();
    if (info.type.empty())
        info.type = "Default";
    info.engineOff = !RenderParams::usesEngine();

    // A name another build stored: the platform's backend is used instead
    // (RenderParams::engineType())
    const std::vector<std::string> types = RenderParams::backendTypes();
    if (!info.engineOff && info.type != "Default"
            && std::find(types.begin(), types.end(), info.type) == types.end())
        info.fellBack = "this version of the program has no '" + info.type + "'";

    std::string reason;
    if (Render::Renderer *renderer = viewer.getExternalRenderer()) {
        info.backend = renderer->runningType();
        if (!info.backend.empty()) {
            info.device = renderer->deviceName();
            info.adapter = renderer->adapterName();
        }
        reason = renderer->fallbackReason();
    }
    else if (!info.engineOff) {
        reason = types.empty() ? "this version of the program has no render engine"
                               : "the render engine could not be set up for the view";
    }
    if (!reason.empty())
        info.fellBack += (info.fellBack.empty() ? "" : "; ") + reason;
    return info;
}

std::vector<RenderInfo> RenderInfo::ofOpenViews()
{
    std::vector<RenderInfo> infos;
    if (!Application::Instance)
        return infos;
    for (auto doc : App::GetApplication().getDocuments()) {
        auto gdoc = Application::Instance->getDocument(doc);
        if (!gdoc)
            continue;
        gdoc->foreachView<View3DInventor>([&infos](View3DInventor *view) {
            if (!view->getViewer())
                return;
            const RenderInfo info = ofViewer(*view->getViewer());
            if (std::find(infos.begin(), infos.end(), info) == infos.end())
                infos.push_back(info);
        });
    }
    return infos;
}

QString RenderInfo::inUse()
{
    if (!RenderParams::usesEngine())
        return QObject::tr("In use: the old rendering, the render engine is off");
    const std::vector<RenderInfo> infos = ofOpenViews();
    if (infos.empty())
        return QObject::tr("In use: shown once a 3D view is open");
    QStringList lines;
    for (const auto &info : infos) {
        // the details, in a parenthesis, are for the tool tip
        const QString reason = QString::fromUtf8(info.fellBack.c_str())
            .section(QStringLiteral(" ("), 0, 0);
        if (info.backend.empty()) {
            lines << (reason.isEmpty()
                    ? QObject::tr("In use: shown once the 3D view is drawn")
                    : QObject::tr("In use: the old rendering (%1)").arg(reason));
            continue;
        }
        QString device = QString::fromUtf8(info.adapter.c_str());
        if (device.isEmpty()) {
            // The device's line starts with the backend's own name for
            // itself, "Vulkan 1.3 / vendor ...": said already
            device = QString::fromUtf8(info.device.c_str());
            const QString separator = QStringLiteral(" / ");
            const auto pos = device.indexOf(separator);
            if (pos >= 0)
                device = device.mid(pos + separator.size());
        }
        const QString backend = QString::fromUtf8(info.backend.c_str());
        QString line = device.isEmpty()
            ? QObject::tr("In use: %1").arg(backend)
            : QObject::tr("In use: %1, on %2").arg(backend, device);
        if (!reason.isEmpty())
            line += QStringLiteral(" (%1)").arg(reason);
        lines << line;
    }
    return lines.join(QLatin1Char('\n'));
}

QString RenderInfo::inUseToolTip()
{
    QStringList lines(QObject::tr("What draws the open 3D views now."));
    for (const auto &info : ofOpenViews()) {
        const QString device = QString::fromUtf8(info.device.c_str());
        const QString reason = QString::fromUtf8(info.fellBack.c_str());
        for (const QString &line : {device, reason}) {
            if (!line.isEmpty() && !lines.contains(line))
                lines << line;
        }
    }
    // rich text, so that a long line wraps; escaped, as a driver names itself
    return QStringLiteral("<p>%1</p>").arg(
        lines.join(QLatin1Char('\n')).toHtmlEscaped().replace(
            QLatin1Char('\n'), QStringLiteral("<br>")));
}

void RenderInfo::follow(QLabel *label)
{
    // Read again while shown, not once after Apply: that hands the views
    // their new backend, which starts at their next frame.
    auto timer = new QTimer(label);
    QObject::connect(timer, &QTimer::timeout, label, [label]() {
        if (!label->isVisible())
            return;
        const QString text = inUse();
        if (label->text() != text)
            label->setText(text);
        const QString tip = inUseToolTip();
        if (label->toolTip() != tip)
            label->setToolTip(tip);
    });
    label->setText(inUse());
    label->setToolTip(inUseToolTip());
    timer->start(300);
}

bool RenderInfo::operator==(const RenderInfo &other) const
{
    return type == other.type && backend == other.backend && adapter == other.adapter
        && device == other.device && fellBack == other.fellBack && engineOff == other.engineOff;
}

PyObject *RenderInfo::getPyObject() const
{
    Py::Dict dict;
    dict.setItem("type", Py::String(type, "utf-8"));
    if (backend.empty())
        dict.setItem("backend", Py::None());
    else
        dict.setItem("backend", Py::String(backend, "utf-8"));
    dict.setItem("adapter", Py::String(adapter, "utf-8"));
    dict.setItem("device", Py::String(device, "utf-8"));
    if (fellBack.empty())
        dict.setItem("fellBack", Py::Boolean(false));
    else
        dict.setItem("fellBack", Py::String(fellBack, "utf-8"));
    return Py::new_reference_to(dict);
}
