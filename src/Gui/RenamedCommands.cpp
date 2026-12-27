// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "RenamedCommands.h"

namespace
{

struct Renamed
{
    const char* old;
    /// today's name, or nullptr: no command does the same
    const char* today;
    /// the workbench that has it, nullptr for one that is always there
    const char* workbench;
    /// for one that is gone: what comes nearest
    const char* nearest;
};

// Against the version of 2025-10-15. Path_X is not here where it is CAM_X today: a rule
constexpr Renamed Commands[] = {
    {"Arch_Floor", "Arch_Level", "BIMWorkbench", nullptr},
    {"Materials_Edit", "Material_Edit", "MaterialWorkbench", nullptr},
    // its first two entries are the ones the circles' own menu had
    {"Sketcher_CompCreateCircle", "Sketcher_CompCreateConic", "SketcherWorkbench", nullptr},
    {"Start_StartPage", "Start_Start", nullptr, nullptr},
    {"TechDraw_PrintAll", "TechDraw_Print", "TechDrawWorkbench", nullptr},

    {"Arch_3Views", nullptr, nullptr, nullptr},
    {"Arch_BuildingPart", nullptr, nullptr, "Arch_Level, Arch_Building"},
    {"Arch_CutLine", nullptr, nullptr, "Arch_CutPlane"},
    {"Arch_Project", nullptr, nullptr, "BIM_Project"},
    {"Arch_Structure", nullptr, nullptr, "BIM_Column, BIM_Beam, BIM_Slab"},
    {"Assembly_CreateJointPlanar", nullptr, nullptr, "Assembly_CreateJointDistance"},
    {"Assembly_CreateJointTangent", nullptr, nullptr, "Assembly_CreateJointDistance"},
    {"Draft_AddPoint", nullptr, nullptr, "Draft_Edit"},
    {"Draft_DelPoint", nullptr, nullptr, "Draft_Edit"},
    {"Path_Copy", nullptr, nullptr, "CAM_OperationCopy"},
    {"Path_Hop", nullptr, nullptr, nullptr},
};

constexpr const char* Workbenches[][2] = {
    {"ArchWorkbench", "BIMWorkbench"},
    {"PathWorkbench", "CAMWorkbench"},
};

const std::string OldCam = "Path_";
const std::string Cam = "CAM_";

const Renamed* find(const std::string& old)
{
    for (const auto& each : Commands) {
        if (old == each.old) {
            return &each;
        }
    }
    return nullptr;
}

bool startsWith(const std::string& name, const std::string& prefix)
{
    return name.size() > prefix.size() && name.compare(0, prefix.size(), prefix) == 0;
}

}  // namespace

std::string Gui::RenamedCommands::today(const std::string& old)
{
    if (const auto* entry = find(old)) {
        return entry->today ? entry->today : std::string();
    }
    return startsWith(old, OldCam) ? Cam + old.substr(OldCam.size()) : std::string();
}

std::string Gui::RenamedCommands::broughtBy(const std::string& old)
{
    if (const auto* entry = find(old)) {
        return entry->workbench ? entry->workbench : std::string();
    }
    return startsWith(old, OldCam) ? "CAMWorkbench" : std::string();
}

std::string Gui::RenamedCommands::nearest(const std::string& old)
{
    const auto* entry = find(old);
    return entry && entry->nearest ? entry->nearest : std::string();
}

std::vector<std::string> Gui::RenamedCommands::before(const std::string& name)
{
    std::vector<std::string> names;
    for (const auto& each : Commands) {
        if (each.today && name == each.today) {
            names.emplace_back(each.old);
        }
    }
    if (startsWith(name, Cam)) {
        std::string old = OldCam + name.substr(Cam.size());
        if (!find(old)) {
            names.push_back(std::move(old));
        }
    }
    return names;
}

std::string Gui::RenamedCommands::workbenchToday(const std::string& old)
{
    for (const auto& each : Workbenches) {
        if (old == each[0]) {
            return each[1];
        }
    }
    return {};
}

std::vector<std::string> Gui::RenamedCommands::workbenchBefore(const std::string& name)
{
    std::vector<std::string> names;
    for (const auto& each : Workbenches) {
        if (name == each[1]) {
            names.emplace_back(each[0]);
        }
    }
    return names;
}
