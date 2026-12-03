/****************************************************************************
 *   Copyright (c) 2024 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#ifndef GUI_DIALOG_SYNCVIEWPROPERTY_H
#define GUI_DIALOG_SYNCVIEWPROPERTY_H

#include <vector>

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Exception.h>
#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/View3DInventor.h>

namespace Gui {
namespace Dialog {

/// A preference page's "Synchronize" (the Draw Styles page's ShadowSync and
/// HiddenLineSync, the Render page's Sync): set the named property of the
/// 3D views \a mode names to \a value. 0 none, 1 the active view, 2 every
/// view of the active document, 3 every view of every open document. A view
/// without the property, or with one of another type, is left alone: the
/// property is never created here.
template<class PropertyT, class ValueT>
void setViewProperty(long mode, const char *propertyName, const ValueT &value)
{
    std::vector<Gui::View3DInventor*> views;
    if (mode == 1) {
        if (auto view = Base::freecad_dynamic_cast<Gui::View3DInventor>(
            Gui::Application::Instance->activeView())) {
            views.push_back(view);
        }
    }
    else if (mode == 2) {
        if (auto gdoc = Gui::Application::Instance->activeDocument()) {
            gdoc->foreachView<Gui::View3DInventor>(
                [&](Gui::View3DInventor *view) {
                    views.push_back(view);
                }
            );
        }
    }
    else if (mode == 3) {
        for (const auto &it : App::GetApplication().getDocumentMap()) {
            if (auto gdoc = Gui::Application::Instance->getDocument(it.second)) {
                gdoc->foreachView<Gui::View3DInventor>(
                    [&](Gui::View3DInventor *view) {
                        views.push_back(view);
                    }
                );
            }
        }
    }
    for (auto view : views) {
        if (auto prop = Base::freecad_dynamic_cast<PropertyT>(view->getPropertyByName(propertyName))) {
            try {
                prop->setValue(value);
            } catch (Base::Exception &e) {
                e.ReportException();
            }
        }
    }
}

} // namespace Dialog
} // namespace Gui

#endif // GUI_DIALOG_SYNCVIEWPROPERTY_H
