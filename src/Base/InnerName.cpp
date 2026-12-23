// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "InnerName.h"

bool Base::isInnerName(const std::string& name)
{
    // ':' is a drive's or a stream's on Windows, and no name of ours has one;
    // nor a control character, a line end among them
    if (name.empty() || name.front() == '/' || name.front() == '\\') {
        return false;
    }
    std::size_t start = 0;
    for (std::size_t i = 0; i <= name.size(); ++i) {
        if (i < name.size()) {
            const char c = name[i];
            if (c == ':' || (static_cast<unsigned char>(c) < 0x20)) {
                return false;
            }
            if (c != '/' && c != '\\') {
                continue;
            }
        }
        if (name.compare(start, i - start, "..") == 0) {
            return false;
        }
        start = i + 1;
    }
    return true;
}
