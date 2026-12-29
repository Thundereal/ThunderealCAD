// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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


#include "PreCompiled.h"

#ifndef _PreComp_
#include <algorithm>
#include <vector>
#endif

#include <App/Document.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/View3DInventor.h>
#include <Mod/PMI/App/Datum.h>

#include "ActiveDatum.h"
#include "TaskCallout.h"

using namespace PMIGui;

namespace
{
std::vector<Gui::View3DInventor*> views(const App::Document* doc)
{
    std::vector<Gui::View3DInventor*> out;
    if (auto gdoc = Gui::Application::Instance->getDocument(doc)) {
        for (auto mdi : gdoc->getMDIViewsOfType(Gui::View3DInventor::getClassTypeId())) {
            out.push_back(static_cast<Gui::View3DInventor*>(mdi));
        }
    }
    return out;
}

/// No view of \a doc has one any more
void clear(const App::Document* doc)
{
    for (auto mdi : views(doc)) {
        if (mdi->getActiveObject<App::DocumentObject*>(PMIDATUMKEY)) {
            mdi->setActiveObject(nullptr, PMIDATUMKEY);
        }
    }
}
}  // namespace

PMI::Datum* ActiveDatum::of(const App::Document* doc)
{
    for (auto mdi : views(doc)) {
        auto datum = freecad_cast<PMI::Datum*>(
            mdi->getActiveObject<App::DocumentObject*>(PMIDATUMKEY));
        if (datum) {
            return datum;
        }
    }
    return nullptr;
}

void ActiveDatum::set(PMI::Datum* datum)
{
    auto doc = datum ? datum->getDocument() : nullptr;
    if (!doc) {
        return;
    }
    if (of(doc) != datum) {
        clear(doc);
        const auto all = views(doc);
        auto front = qobject_cast<Gui::View3DInventor*>(
            Gui::Application::Instance->getDocument(doc)->getActiveView());
        if (!front && !all.empty()) {
            front = all.front();
        }
        if (front) {
            front->setActiveObject(datum, PMIDATUMKEY);
        }
    }
    TaskDlgCallout::nextTargetChanged(doc);
}

void ActiveDatum::letGo(const App::Document* doc)
{
    clear(doc);
    TaskDlgCallout::nextTargetChanged(doc);
}

int ActiveDatum::next(const PMI::Datum* datum)
{
    long last = 0;
    for (auto target : datum->getTargets()) {
        last = std::max(last, target->Number.getValue());
    }
    return static_cast<int>(last) + 1;
}
