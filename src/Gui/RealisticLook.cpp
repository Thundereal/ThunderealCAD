/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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
# include <algorithm>
# include <cmath>
# include <functional>
# include <string>
# include <cstring>
# include <sstream>
# include <vector>
#endif

#include <App/PropertyContainer.h>
#include <App/PropertyFile.h>
#include <App/PropertyGeo.h>
#include <App/PropertyStandard.h>
#include <Base/Tools.h>

#include "RealisticLook.h"
#include "RenderParams.h"
#include "ViewParams.h"
#include "Renderer/Environment.h"

using namespace Gui;

namespace {

const char *const ListName = "Render_SetByUser";
/// In the list: the user asked for the standard look, past the preferences
const char *const StandardMark = "Standard";
const char *const RoomName = "Render_PBREnvPreset";
const char *const PictureName = "Render_PBREnvImage";

int programChanges = 0;

/// What belongs to the room a view stands in: how bright it is, and its lamp
struct RoomLook
{
    double intensity;
    double backgroundBrightness;
    double lightIntensity;
    uint32_t lightColor;
    Base::Vector3d lightDirection;
    double shadowTransparency;
    long shadowBorder;
};

/// The one the look starts with has its values as the `realistic=` ones of
/// RenderParams.py and ViewParams.py, the others here. \a room is a
/// Render::EnvPreset.
const RoomLook &roomLook(long room)
{
    static const Base::Vector3d key(RenderParams::realisticLightDirectionX(),
                                    RenderParams::realisticLightDirectionY(),
                                    RenderParams::realisticLightDirectionZ());
    static const RoomLook first {RenderParams::realisticPBREnvIntensity(),
                                 RenderParams::realisticPBREnvBackgroundBrightness(),
                                 RenderParams::realisticLightIntensity(),
                                 uint32_t(RenderParams::realisticLightColor()),
                                 key,
                                 ViewParams::realisticShadowTransparency(),
                                 ViewParams::realisticShadowSmoothBorder()};
    static const RoomLook tent {0.77, 1.0, 1.1, 0xffffffff, key, 0.82, 100};
    // from high up, and nearly no shadow
    static const RoomLook overcast {0.78, 1.0, 0.9, 0xffffffff,
                                    Base::Vector3d(-0.1, 0.3, -0.95), 0.75, 100};
    // through the window
    static const RoomLook interior {0.57, 1.0, 1.1, 0xf2f7ffff,
                                    Base::Vector3d(0.2, 0.75, -0.62), 0.5, 100};
    // from where the sun stands, warm
    static const RoomLook sunset {0.6, 1.0, 2.0, 0xffd9adff,
                                  Base::Vector3d(-0.724, -0.338, -0.602), 0.5, 90};
    // and what an earlier room had, or a picture, with the look
    static const RoomLook studio {0.6, 2.08, 2.0, 0xffffffff, key, 0.45, 90};
    if (room == RenderParams::realisticPBREnvPreset())
        return first;
    switch (room) {
    case Render::EnvLightTent:
        return tent;
    case Render::EnvOvercast:
        return overcast;
    case Render::EnvInterior:
        return interior;
    case Render::EnvSunset:
        return sunset;
    default:
        return studio;
    }
}

/// The room the view stands in, or -1 with a picture for one
long roomOf(const App::PropertyContainer *view)
{
    auto picture = Base::freecad_dynamic_cast<App::PropertyFile>(
        view->getPropertyByName(PictureName));
    if (picture && !picture->isEmpty())
        return -1;
    auto room = Base::freecad_dynamic_cast<App::PropertyEnumeration>(
        view->getPropertyByName(RoomName));
    return room ? room->getValue() : RenderParams::realisticPBREnvPreset();
}

/// One setting of the look
struct Setting
{
    const char *name;
    /// Write the value of the look, or the preference. One the user has
    /// changed goes before the look, unless \a standard. \a room is the one
    /// the view stands in.
    std::function<void(App::Property &, bool on, bool standard, long room)> write;
    /// Whether it holds what the program comes with
    std::function<bool(const App::Property &)> isDefault;
};

bool same(double a, double b)
{
    return std::fabs(a - b) < 1e-5;
}

bool contains(const std::vector<std::string> &names, const char *name)
{
    return std::find(names.begin(), names.end(), name) != names.end();
}

/// The settings whose preference the user has set from a realistic view
std::vector<std::string> notedPreferences()
{
    std::vector<std::string> names;
    std::istringstream stream(RenderParams::getRealisticSetByUser());
    for (std::string name; std::getline(stream, name, ';');) {
        if (!name.empty())
            names.push_back(name);
    }
    return names;
}

bool same(const Base::Vector3d &a, const Base::Vector3d &b)
{
    return same(a.x, b.x) && same(a.y, b.y) && same(a.z, b.z);
}

bool same(const App::Color &a, const App::Color &b)
{
    return a.getPackedValue() == b.getPackedValue();
}

template<class PropT, class ValueT>
Setting setting(const char *name, std::function<ValueT()> preference,
                const ValueT &standard, std::function<ValueT(long room)> realistic)
{
    return {name,
            [=](App::Property &prop, bool on, bool useStandard, long room) {
                auto p = Base::freecad_dynamic_cast<PropT>(&prop);
                if (!p)
                    return;
                const ValueT preferred = preference();
                const bool users = !useStandard
                    && (!same(preferred, standard) || contains(notedPreferences(), name));
                const ValueT value = on && !users ? realistic(room) : preferred;
                if (!same(p->getValue(), value))
                    p->setValue(value);
            },
            [=](const App::Property &prop) {
                auto p = Base::freecad_dynamic_cast<const PropT>(&prop);
                return !p || same(p->getValue(), standard);
            }};
}

#define LOOK_SETTING(_prop, _type, _value, _params, _name) \
    setting<App::_type, _value>(_prop, &_params::get##_name, \
                                _params::default##_name(),                     \
                                [](long) -> _value { return _params::realistic##_name(); })

/// One that goes with the room
#define ROOM_SETTING(_prop, _type, _value, _params, _name, _member) \
    setting<App::_type, _value>(_prop, &_params::get##_name,        \
                                _params::default##_name(),          \
                                [](long room) -> _value { return roomLook(room)._member; })

const std::vector<Setting> &settings()
{
    using Base::Vector3d;
    static const std::vector<Setting> all {
        // first: the others ask for the room
        LOOK_SETTING(RoomName, PropertyEnumeration, long, RenderParams, PBREnvPreset),
        ROOM_SETTING("Render_PBREnvIntensity", PropertyFloat, double, RenderParams,
                     PBREnvIntensity, intensity),
        LOOK_SETTING("Render_PBREnvBackground", PropertyBool, bool, RenderParams, PBREnvBackground),
        ROOM_SETTING("Render_PBREnvBackgroundBrightness", PropertyFloat, double, RenderParams,
                     PBREnvBackgroundBrightness, backgroundBrightness),
        LOOK_SETTING("Render_PBREnvBlur", PropertyFloat, double, RenderParams, PBREnvBlur),
        LOOK_SETTING("Render_EdgeLines", PropertyBool, bool, RenderParams, EdgeLines),
        LOOK_SETTING("Render_PlainPartLook", PropertyBool, bool, RenderParams, PlainPartLook),
        LOOK_SETTING("Render_PBRHighlightKnee", PropertyFloat, double, RenderParams,
                     PBRHighlightKnee),
        LOOK_SETTING("Render_AO", PropertyBool, bool, RenderParams, AO),
        LOOK_SETTING("Render_AOMethod", PropertyEnumeration, long, RenderParams, AOMethod),
        LOOK_SETTING("Render_TemporalAccum", PropertyBool, bool, RenderParams, TemporalAccum),
        LOOK_SETTING("Render_Light", PropertyBool, bool, RenderParams, Light),
        ROOM_SETTING("Render_LightIntensity", PropertyFloat, double, RenderParams,
                     LightIntensity, lightIntensity),
        setting<App::PropertyColor, App::Color>(
            "Render_LightColor",
            []() { return App::Color(uint32_t(RenderParams::getLightColor())); },
            App::Color(uint32_t(RenderParams::defaultLightColor())),
            [](long room) { return App::Color(roomLook(room).lightColor); }),
        setting<App::PropertyVector, Vector3d>(
            "Render_LightDirection",
            []() {
                return Vector3d(RenderParams::getLightDirectionX(),
                                RenderParams::getLightDirectionY(),
                                RenderParams::getLightDirectionZ());
            },
            Vector3d(RenderParams::defaultLightDirectionX(),
                     RenderParams::defaultLightDirectionY(),
                     RenderParams::defaultLightDirectionZ()),
            [](long room) { return roomLook(room).lightDirection; }),
        LOOK_SETTING("RenderShadow_ShowGround", PropertyBool, bool, ViewParams, ShadowShowGround),
        LOOK_SETTING("RenderShadow_GroundTransparency", PropertyFloat, double, ViewParams,
                     ShadowGroundTransparency),
        ROOM_SETTING("RenderShadow_Transparency", PropertyFloat, double, ViewParams,
                     ShadowTransparency, shadowTransparency),
        ROOM_SETTING("RenderShadow_SmoothBorder", PropertyInteger, long, ViewParams,
                     ShadowSmoothBorder, shadowBorder),
    };
    return all;
}

App::PropertyStringList *userList(const App::PropertyContainer *view)
{
    return Base::freecad_dynamic_cast<App::PropertyStringList>(
        view->getPropertyByName(ListName));
}

/// The list, made if need be with what is not at the program's default
App::PropertyStringList *needUserList(App::PropertyContainer *view, bool everything = false)
{
    if (auto list = userList(view))
        return list;
    if (view->getPropertyByName(ListName))
        return nullptr;
    std::vector<std::string> names;
    if (everything) {
        for (const auto &it : settings())
            names.emplace_back(it.name);
    }
    else {
        names = RealisticLook::userValues(view);
    }
    auto list = Base::freecad_dynamic_cast<App::PropertyStringList>(view->addDynamicProperty(
        "App::PropertyStringList", ListName, "Render",
        "The render settings of this view that the user has set. Choosing the\n"
        "realistic shading leaves them as they are.",
        App::Prop_Hidden));
    if (list)
        list->setValues(names);
    return list;
}

/// A view that was realistic in another room than the look gives today, without
/// anybody having chosen it, stays there: the look has started with another
/// one before. From then on it counts as chosen.
void keepRoom(App::PropertyContainer *view, std::vector<std::string> &names)
{
    auto prop = Base::freecad_dynamic_cast<App::PropertyEnumeration>(
        view->getPropertyByName(RoomName));
    if (!prop || contains(names, RoomName))
        return;
    const long preferred = RenderParams::getPBREnvPreset();
    const bool users = !contains(names, StandardMark)
        && (preferred != RenderParams::defaultPBREnvPreset()
            || contains(notedPreferences(), RoomName));
    if (prop->getValue() != (users ? preferred : RenderParams::realisticPBREnvPreset()))
        names.emplace_back(RoomName);
}

}  // namespace

std::vector<long> RealisticLook::offeredRooms(long current)
{
    std::vector<long> rooms {Render::EnvPhotoStudio,
                             Render::EnvStudio,
                             Render::EnvLightTent,
                             Render::EnvOvercast,
                             Render::EnvInterior,
                             Render::EnvSunset};
    if (current > Render::EnvStudio && current < Render::EnvPhotoStudio)
        rooms.push_back(current);
    return rooms;
}

const char *const *RealisticLook::roomNames()
{
    // by their numbers (Render::EnvPreset)
    static const char *const names[] = {"Studio",
                                        "Gradient",
                                        "Overcast (earlier)",
                                        "Sunset (earlier)",
                                        "Interior (earlier)",
                                        "Light tent (earlier)",
                                        "Photo studio",
                                        "Light tent",
                                        "Overcast",
                                        "Interior",
                                        "Sunset",
                                        nullptr};
    static_assert(sizeof(names) / sizeof(names[0]) == Render::EnvPresetCount + 1);
    return names;
}

RealisticLook::ProgramChange::ProgramChange()
{
    ++programChanges;
}

RealisticLook::ProgramChange::~ProgramChange()
{
    --programChanges;
}

const char *RealisticLook::userListName()
{
    return ListName;
}

void RealisticLook::apply(App::PropertyContainer *view, bool on)
{
    // Never had the look: nothing to take back
    if (!view || (!on && !userList(view)))
        return;
    ProgramChange guard;
    auto list = needUserList(view);
    if (!list)
        return;
    const auto names = list->getValues();
    const bool standard = contains(names, StandardMark);
    for (const auto &it : settings()) {
        auto prop = view->getPropertyByName(it.name);
        if (prop && !contains(names, it.name))
            it.write(*prop, on, standard, roomOf(view));
    }
}

std::vector<std::string> RealisticLook::userValues(const App::PropertyContainer *view)
{
    std::vector<std::string> names;
    if (!view)
        return names;
    if (auto list = userList(view))
        return list->getValues();
    for (const auto &it : settings()) {
        auto prop = view->getPropertyByName(it.name);
        if (prop && !it.isDefault(*prop))
            names.emplace_back(it.name);
    }
    return names;
}

void RealisticLook::afterSavedView(App::PropertyContainer *view,
                                   const std::vector<std::string> &carried,
                                   const std::vector<std::string> &users, bool on)
{
    if (!view)
        return;
    {
        ProgramChange guard;
        auto list = needUserList(view);
        if (!list)
            return;
        auto names = list->getValues();
        for (const auto &it : settings()) {
            if (!contains(carried, it.name))
                continue;
            names.erase(std::remove(names.begin(), names.end(), it.name), names.end());
            if (contains(users, it.name))
                names.emplace_back(it.name);
        }
        // Made in the realistic shading, which nothing but the look says: it
        // keeps the room it shows
        const auto lookOnly = [&](const char *name) {
            auto prop = Base::freecad_dynamic_cast<App::PropertyBool>(
                view->getPropertyByName(name));
            return prop && prop->getValue() && contains(carried, name) && !contains(users, name);
        };
        if (on && contains(carried, RoomName) && lookOnly("Render_PlainPartLook"))
            keepRoom(view, names);
        list->setValues(names);
    }
    apply(view, on);
}

void RealisticLook::useStandard(App::PropertyContainer *view)
{
    if (!view)
        return;
    RenderParams::setRealisticSetByUser("");
    {
        ProgramChange guard;
        if (auto list = needUserList(view))
            list->setValues(std::vector<std::string>(1, StandardMark));
    }
    apply(view, true);
}

void RealisticLook::notePreference(const char *name)
{
    const auto &all = settings();
    const bool known = std::any_of(all.begin(), all.end(), [name](const Setting &it) {
        return std::strcmp(it.name, name) == 0;
    });
    if (!known || contains(notedPreferences(), name))
        return;
    std::string names = RenderParams::getRealisticSetByUser();
    if (!names.empty())
        names += ';';
    RenderParams::setRealisticSetByUser(names + name);
}

bool RealisticLook::hasUserValues(const App::PropertyContainer *view)
{
    auto list = view ? userList(view) : nullptr;
    return list && list->getSize() > (contains(list->getValues(), StandardMark) ? 1 : 0);
}

void RealisticLook::onChanged(App::PropertyContainer *view, const App::Property *prop, bool on)
{
    if (programChanges || !view || !prop || !prop->getName())
        return;
    const char *name = prop->getName();
    if (on && std::strcmp(name, PictureName) == 0)
        apply(view, true);
    for (const auto &it : settings()) {
        if (std::string(name) != it.name)
            continue;
        ProgramChange guard;
        auto list = needUserList(view);
        if (list && !contains(list->getValues(), name)) {
            auto names = list->getValues();
            names.emplace_back(name);
            list->setValues(names);
        }
        // Another room comes with its own lamp
        if (on && std::strcmp(name, RoomName) == 0)
            apply(view, true);
        return;
    }
}

void RealisticLook::beforeRestore(App::PropertyContainer *view)
{
    if (!view || !userList(view))
        return;
    ProgramChange guard;
    for (const auto &it : settings()) {
        if (auto prop = view->getPropertyByName(it.name))
            it.write(*prop, false, false, 0);
    }
    view->removeDynamicProperty(ListName);
}

void RealisticLook::afterRestore(App::PropertyContainer *view, bool on)
{
    if (!view || !on)
        return;
    ProgramChange guard;
    auto list = userList(view);
    if (!list) {
        needUserList(view, true);
        return;
    }
    auto names = list->getValues();
    keepRoom(view, names);
    if (names.size() != list->getValues().size())
        list->setValues(names);
    // What a file does not carry is this computer's: it takes the look here.
    // The rest stays as the file has it.
    for (const auto &it : settings()) {
        auto prop = view->getPropertyByName(it.name);
        if (prop && prop->testStatus(App::Property::PropNoPersist)
            && !contains(list->getValues(), it.name))
            it.write(*prop, true, contains(list->getValues(), StandardMark), roomOf(view));
    }
}
