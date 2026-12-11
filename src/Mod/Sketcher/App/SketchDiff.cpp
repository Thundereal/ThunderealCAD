// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "SketchDiff.h"

using namespace Sketcher;

int SketchDiff::Result::count(const std::vector<Item>& items, Change change)
{
    int n = 0;
    for (const auto& item : items) {
        n += item.change == change ? 1 : 0;
    }
    return n;
}

bool SketchDiff::Result::same() const
{
    for (const auto* list : {&geometry, &external, &constraints}) {
        for (const auto& item : *list) {
            if (item.change != Change::Same) {
                return false;
            }
        }
    }
    return true;
}

const char* SketchDiff::name(Change change)
{
    switch (change) {
        case Change::Added:
            return "added";
        case Change::Removed:
            return "removed";
        case Change::Changed:
            return "changed";
        case Change::Same:
        default:
            return "same";
    }
}

SketchDiff::Result SketchDiff::compare(const State&, const State&)
{
    // Not yet: nothing is compared
    return {};
}
