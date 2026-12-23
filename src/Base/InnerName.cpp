// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "InnerName.h"

bool Base::isInnerName(const std::string& name)
{
    if (name.empty() || name.front() == '/' || name.front() == '\\') {
        return false;
    }
    std::size_t start = 0;
    for (std::size_t i = 0; i <= name.size(); ++i) {
        if (i < name.size()) {
            const char c = name[i];
#ifdef _WIN32
            // ':' is a drive's or a stream's there. Elsewhere a document may
            // have a file with one, or with a control character: attached
            // files were once saved under their own name ("photo 12:30.png")
            if (c == ':' || (static_cast<unsigned char>(c) < 0x20)) {
                return false;
            }
#endif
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
